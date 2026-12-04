package com.devops.ticketing.inventory;

import com.devops.ticketing.common.idempotency.Hashes;
import com.devops.ticketing.common.web.ApiException;
import io.micrometer.core.instrument.MeterRegistry;
import java.time.Instant;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import org.redisson.api.RLock;
import org.redisson.api.RedissonClient;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * Where each tool is used (and why):
 * <ul>
 *   <li><b>Lua</b> (reserve): the hot path. Check + decrement + hold + expiry registration in one atomic Redis step.
 *       No lock, so throughput scales with Redis, and stock never goes negative.</li>
 *   <li><b>Lua</b> (confirm/release/sweep): each transition is gated by {@code ZREM} on the hold, so concurrent
 *       confirm/release/sweep resolve to exactly one winner within Redis.</li>
 *   <li><b>Redisson lock {@code lock:resv:{id}}</b> (confirm/release only): confirm and release are TWO-resource
 *       operations (Redis state + PostgreSQL row/counters). Lua cannot span PostgreSQL, so the lock serialises
 *       the pair per reservation across all instances (payment confirm vs. saga compensation vs. retries) and
 *       keeps the PG audit trail consistent with the Redis state. The lock is per reservation, never global,
 *       so it does not serialise unrelated orders.</li>
 * </ul>
 */
@Service
public class ReservationService {

    public record Reservation(String reservationId, Instant expiresAt, boolean replay) {}

    public enum ReleaseOutcome { RESTORED, NOOP, UNKNOWN }

    private final InventoryRedis redis;
    private final RedissonClient redisson;
    private final JdbcTemplate jdbc;
    private final TransactionTemplate tx;
    private final InventoryProperties props;
    private final MeterRegistry meters;

    public ReservationService(InventoryRedis redis, RedissonClient redisson, JdbcTemplate jdbc,
                              TransactionTemplate tx, InventoryProperties props, MeterRegistry meters) {
        this.redis = redis;
        this.redisson = redisson;
        this.jdbc = jdbc;
        this.tx = tx;
        this.props = props;
        this.meters = meters;
    }

    /** Deterministic id: a retried reserve for the same order returns the same hold instead of a second one. */
    public static String reservationId(String orderId, String eventId, String sku) {
        return Hashes.deterministicUuid(orderId + "|" + eventId + "|" + sku).toString();
    }

    public Reservation reserve(String eventId, String sku, int quantity, String orderId) {
        String id = reservationId(orderId, eventId, sku);
        InventoryRedis.Result r = redis.reserve(id, eventId, sku, orderId, quantity,
                props.reservationTtl().toSeconds(), props.hashGrace().toSeconds());
        meters.counter("inventory.reserve", "result", String.valueOf(r.code())).increment();
        if (r.is(1) || r.is(2)) {
            return new Reservation(id, Instant.ofEpochMilli(r.expiresAt()), r.is(2));
        }
        if (r.is(0)) throw new ApiException(HttpStatus.CONFLICT, "INSUFFICIENT_STOCK", "not enough stock for " + eventId + "/" + sku);
        if (r.is(-1)) throw new ApiException(HttpStatus.NOT_FOUND, "STOCK_NOT_LOADED", "no stock loaded for " + eventId + "/" + sku);
        throw new ApiException(HttpStatus.CONFLICT, "RESERVATION_NOT_ACTIVE", "reservation for order " + orderId + " was already released or expired");
    }

    /** Idempotent. Throws 409 if the hold was released/expired, 404 if unknown. */
    public void confirm(String reservationId) {
        withLock(reservationId, () -> tx.executeWithoutResult(status -> {
            Map<Object, Object> h = redis.reservation(reservationId);
            if (h.isEmpty()) throw new ApiException(HttpStatus.NOT_FOUND, "RESERVATION_NOT_FOUND", "reservation " + reservationId + " not found or expired");
            String eventId = (String) h.get("eventId");
            String sku = (String) h.get("sku");
            int qty = Integer.parseInt((String) h.get("qty"));
            // 1) PG first (inside the TX) ...
            int inserted = jdbc.update(
                    "INSERT INTO reservation(id, event_id, sku, quantity, order_id, status, confirmed_at) "
                            + "VALUES (?::uuid,?,?,?,?,'CONFIRMED',now()) ON CONFLICT (id) DO NOTHING",
                    reservationId, eventId, sku, qty, h.get("orderId"));
            if (inserted == 1) {
                jdbc.update("INSERT INTO inventory_item(event_id, sku, total_quantity, sold_quantity) VALUES (?,?,0,?) "
                        + "ON CONFLICT (event_id, sku) DO UPDATE SET sold_quantity = inventory_item.sold_quantity + EXCLUDED.sold_quantity, updated_at = now()",
                        eventId, sku, qty);
            }
            // 2) ... then the atomic Redis transition; a refusal rolls the PG TX back.
            InventoryRedis.Result r = redis.confirm(reservationId, props.confirmedRetention().toSeconds());
            if (!(r.is(1) || r.is(2))) {
                throw new ApiException(HttpStatus.CONFLICT, "RESERVATION_NOT_ACTIVE",
                        "reservation " + reservationId + " cannot be confirmed (" + r.detail() + ")");
            }
            meters.counter("inventory.confirm").increment();
        }));
    }

    /** Idempotent stock restore; used by explicit release, the payment.failed saga step. */
    public ReleaseOutcome release(String reservationId) {
        return withLock(reservationId, () -> {
            Map<Object, Object> h = redis.reservation(reservationId);
            InventoryRedis.Result r = redis.release(reservationId, "RELEASED");
            if (r.is(1)) {
                jdbc.update("INSERT INTO reservation(id, event_id, sku, quantity, order_id, status, released_at) "
                                + "VALUES (?::uuid,?,?,?,?,'RELEASED',now()) ON CONFLICT (id) DO NOTHING",
                        reservationId, h.get("eventId"), h.get("sku"), Integer.parseInt((String) h.get("qty")), h.get("orderId"));
                meters.counter("inventory.release", "result", "restored").increment();
                return ReleaseOutcome.RESTORED;
            }
            meters.counter("inventory.release", "result", r.is(-1) ? "unknown" : "noop").increment();
            return r.is(-1) ? ReleaseOutcome.UNKNOWN : ReleaseOutcome.NOOP;
        });
    }

    private <T> T withLock(String reservationId, java.util.function.Supplier<T> action) {
        RLock lock = redisson.getLock("lock:resv:" + reservationId);
        boolean locked = false;
        try {
            locked = lock.tryLock(props.lockWait().toMillis(), -1, TimeUnit.MILLISECONDS); // -1 => watchdog lease renewal
            if (!locked) {
                throw new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "LOCK_TIMEOUT", "reservation " + reservationId + " is busy, retry");
            }
            return action.get();
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "INTERRUPTED", "interrupted while waiting for lock");
        } finally {
            if (locked && lock.isHeldByCurrentThread()) lock.unlock();
        }
    }

    private void withLock(String reservationId, Runnable action) {
        withLock(reservationId, () -> {
            action.run();
            return null;
        });
    }
}
