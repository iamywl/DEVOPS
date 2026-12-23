package com.devops.ticketing.inventory;

import com.devops.ticketing.common.idempotency.Hashes;
import com.devops.ticketing.common.web.ApiException;
import io.micrometer.core.instrument.MeterRegistry;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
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

    private static final Logger log = LoggerFactory.getLogger(ReservationService.class);

    /** Lifetime of a hash that is CONFIRMED in Redis but not yet recorded in PostgreSQL: it is then the only proof of the sale. */
    private static final java.time.Duration UNRECORDED_RETENTION = java.time.Duration.ofHours(24);

    public record Reservation(String reservationId, Instant expiresAt, boolean replay) {}

    public enum ReleaseOutcome { RESTORED, CONFIRMATION_CANCELLED, NOOP, UNKNOWN }

    private final InventoryRedis redis;
    private final RedissonClient redisson;
    private final JdbcTemplate jdbc;
    private final TransactionTemplate tx;
    private final InventoryProperties props;
    private final MeterRegistry meters;
    private final StockBuckets buckets;
    private final ItemPrices prices;

    public ReservationService(InventoryRedis redis, RedissonClient redisson, JdbcTemplate jdbc,
                              TransactionTemplate tx, InventoryProperties props, MeterRegistry meters, StockBuckets buckets,
                              ItemPrices prices) {
        this.prices = prices;
        this.buckets = buckets;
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

    /**
     * Reserve for a paying order: the amount is checked BEFORE the hold is taken, so a refusal leaves nothing to undo.
     * It is checked on a replay too; otherwise a client could take a hold with the right amount and pay a different one.
     * {@code amount == null} means the caller predates the check (order-payment-service up to 0.2.7 during a rolling deploy).
     */
    public Reservation reserve(String eventId, String sku, int quantity, String orderId, BigDecimal amount, String currency) {
        if (amount != null) {
            try {
                prices.requireExact(eventId, sku, quantity, amount, currency);
            } catch (ApiException e) {
                meters.counter("inventory.reserve", "result", e.code().toLowerCase()).increment();
                throw e;
            }
        }
        return reserve(eventId, sku, quantity, orderId);
    }

    public Reservation reserve(String eventId, String sku, int quantity, String orderId) {
        String id = reservationId(orderId, eventId, sku);
        // TS-139: the confirmed hash lives only for confirmedRetention. A later retry of the same order (crash before the
        // order row was written) must find the seat it already owns: without this, Lua would take a second seat, or
        // answer "sold out" for a seat this order has. One primary-key lookup.
        if (confirmedInPg(id)) {
            meters.counter("inventory.reserve", "result", "confirmed_replay").increment();
            return new Reservation(id, Instant.now(), true);
        }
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

    /**
     * Idempotent. Throws 409 if the hold was released/expired, 404 if unknown, 409 CAPACITY_EXCEEDED if PostgreSQL
     * (the authority on total seats) refuses the sale.
     *
     * <p>Order of operations matters for connection-pool health (TS-060): the Redis transition (atomic gate) runs
     * first and holds NO database connection; the PostgreSQL transaction afterwards is two short statements and the
     * hot {@code inventory_item} row lock is taken last and released at commit. Previously the transaction (and the
     * hot-row lock) stayed open across the hash read and the Lua call, so every confirm of an event serialised on
     * the row for several Redis round trips while holding a pooled connection.
     */
    public void confirm(String reservationId) {
        withLock(reservationId, () -> {
            Map<Object, Object> h = redis.reservation(reservationId);
            if (h.isEmpty()) {
                if (confirmedInPg(reservationId)) return; // TS-139: replay after the confirmed hash expired
                meters.counter("inventory.confirm.refused", "reason", "not_found").increment();
                throw new ApiException(HttpStatus.NOT_FOUND, "RESERVATION_NOT_FOUND", "reservation " + reservationId + " not found (hash gone: lost in a Redis failover or evicted)");
            }
            String eventId = (String) h.get("eventId");
            String sku = (String) h.get("sku");
            int qty = Integer.parseInt((String) h.get("qty"));
            // 1) atomic Redis gate: exactly one transition wins (confirm vs release vs sweep). No DB connection held.
            InventoryRedis.Result r = redis.confirm(reservationId, UNRECORDED_RETENTION.toSeconds());
            if (!(r.is(1) || r.is(2))) {
                // -1: the hash vanished between the read above and the Lua call; 0 + detail: the state it is in.
                // EXPIRED = the hold's TTL really elapsed before this confirm reached Redis (TS-110).
                if (r.is(-1)) {
                    meters.counter("inventory.confirm.refused", "reason", "not_found").increment();
                    throw new ApiException(HttpStatus.NOT_FOUND, "RESERVATION_NOT_FOUND", "reservation " + reservationId + " not found");
                }
                boolean expired = "EXPIRED".equals(r.detail());
                meters.counter("inventory.confirm.refused", "reason", expired ? "expired" : "not_active").increment();
                throw new ApiException(HttpStatus.CONFLICT, expired ? "RESERVATION_EXPIRED" : "RESERVATION_NOT_ACTIVE",
                        "reservation " + reservationId + " cannot be confirmed (" + r.detail() + ")");
            }
            // 2) durable record + capacity guard. A failure that is not a capacity refusal propagates (HTTP 500);
            //    the retry sees Redis status CONFIRMED (code 2) and just completes this step - idempotent.
            Boolean ok = retryOnDeadlock(() -> tx.execute(status -> {
                int inserted = jdbc.update(
                        "INSERT INTO reservation(id, event_id, sku, quantity, order_id, status, confirmed_at) "
                                + "VALUES (?::uuid,?,?,?,?,'CONFIRMED',now()) ON CONFLICT (id) DO NOTHING",
                        reservationId, eventId, sku, qty, h.get("orderId"));
                if (inserted == 0) return true; // replay: already recorded
                // TS-110: seats come from a stock bucket (no single hot row); sum(capacity) == total keeps the hard cap
                List<int[]> taken = buckets.allocate(eventId, sku, qty);
                if (!taken.isEmpty()) {
                    buckets.recordAllocation(reservationId, taken);
                    return true;
                }
                status.setRollbackOnly(); // no buckets (stock never loaded into PG) or every bucket is full
                return false;
            }));
            if (!Boolean.TRUE.equals(ok)) {
                // The Redis counter said "available" but PostgreSQL says every seat is sold: the counter is inflated
                // (Redis failover lost decrements). Reject, do NOT give the seat back, and pull the counter down.
                redis.cancelConfirmed(reservationId, false, "REJECTED");
                meters.counter("inventory.confirm.rejected", "reason", "capacity").increment();
                try {
                    rebuildStock(eventId, sku, false);
                } catch (RuntimeException e) {
                    log.warn("stock clamp after capacity rejection failed for {}/{}: {}", eventId, sku, e.toString());
                }
                throw new ApiException(HttpStatus.CONFLICT, "CAPACITY_EXCEEDED",
                        "all seats of " + eventId + "/" + sku + " are already sold (authoritative total in PostgreSQL)");
            }
            meters.counter("inventory.confirm").increment();
            // TS-139: PostgreSQL now has the sale, so the hash may go early and Redis does not fill up
            try {
                redis.expireReservation(reservationId, props.confirmedRetention());
            } catch (RuntimeException e) {
                log.warn("could not shorten the hash of confirmed reservation {}: {}", reservationId, e.toString());
            }
        });
    }

    /**
     * Defence in depth for TS-112: a deadlock victim (40P01) rolled back its whole transaction, so running it again is
     * safe (the INSERT/allocate are idempotent per reservation). Bounded; the last failure propagates.
     */
    private <T> T retryOnDeadlock(java.util.function.Supplier<T> work) {
        for (int attempt = 1; ; attempt++) {
            try {
                return work.get();
            } catch (org.springframework.dao.PessimisticLockingFailureException e) {
                if (attempt >= 3) throw e;
                meters.counter("inventory.confirm.deadlock_retry").increment();
                log.warn("confirm transaction lost a lock conflict, retry {}/3: {}", attempt, e.getMostSpecificCause().getMessage());
            }
        }
    }

    /**
     * Saga compensation (payment.failed). Idempotent. Handles BOTH states of a
     * hold: RESERVED (give the seat back) and CONFIRMED (the order was refunded, so the sale is cancelled: PG sold
     * decreases, the reservation becomes CANCELLED, the Redis counter grows back) - TS-053.
     */
    public ReleaseOutcome compensate(String reservationId) {
        return release(reservationId, true);
    }

    /** Explicit release: gives back a RESERVED hold only. A CONFIRMED sale is never undone by this call. */
    public ReleaseOutcome release(String reservationId) {
        return release(reservationId, false);
    }

    private ReleaseOutcome release(String reservationId, boolean cancelConfirmedSale) {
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
            if (cancelConfirmedSale && cancelConfirmed(reservationId, h, r.is(-1) ? null : r.detail())) {
                meters.counter("inventory.release", "result", "confirmation_cancelled").increment();
                return ReleaseOutcome.CONFIRMATION_CANCELLED;
            }
            meters.counter("inventory.release", "result", r.is(-1) ? "unknown" : "noop").increment();
            return r.is(-1) ? ReleaseOutcome.UNKNOWN : ReleaseOutcome.NOOP;
        });
    }

    /** @return true when a confirmed sale was (now) cancelled. Both stores are handled so a retry converges. */
    private boolean cancelConfirmed(String reservationId, Map<Object, Object> h, String redisStatus) {
        boolean pgCancelled = false;
        final String hashEvent = h.isEmpty() ? null : (String) h.get("eventId");
        final String hashSku = h.isEmpty() ? null : (String) h.get("sku");
        if (!h.isEmpty() && "CONFIRMED".equals(redisStatus)) {
            // Redis says CONFIRMED but the PG step may not have run (crash between the two): make PG consistent first.
            int qty = Integer.parseInt((String) h.get("qty"));
            tx.executeWithoutResult(st -> jdbc.update(
                    "INSERT INTO reservation(id, event_id, sku, quantity, order_id, status, confirmed_at, released_at) "
                            + "VALUES (?::uuid,?,?,?,?,'CANCELLED',now(),now()) ON CONFLICT (id) DO NOTHING",
                    reservationId, hashEvent, hashSku, qty, h.get("orderId")));
        }
        // PG side: CONFIRMED -> CANCELLED and give the sold seats back (row locked per reservation, hot row last)
        Map<String, Object> pg = tx.execute(st -> {
            var rows = jdbc.queryForList("SELECT event_id, sku, quantity FROM reservation WHERE id = ?::uuid AND status = 'CONFIRMED' FOR UPDATE", reservationId);
            if (rows.isEmpty()) return null;
            var row = rows.get(0);
            int q = ((Number) row.get("quantity")).intValue();
            jdbc.update("UPDATE reservation SET status = 'CANCELLED', released_at = now() WHERE id = ?::uuid", reservationId);
            buckets.giveBack(reservationId, (String) row.get("event_id"), (String) row.get("sku"), q);
            return row;
        });
        if (pg != null) pgCancelled = true;
        // Redis side: only a CONFIRMED hash gives stock back (Lua is idempotent: a second call sees CANCELLED)
        boolean redisCancelled = false;
        if (!h.isEmpty()) {
            redisCancelled = redis.cancelConfirmed(reservationId, true, "CANCELLED").is(1);
        } else if (pgCancelled) {
            // hash gone (expired / lost in a failover) but PG proves the sale existed
            redis.restoreIfPresent((String) pg.get("event_id"), (String) pg.get("sku"), ((Number) pg.get("quantity")).longValue());
        }
        return pgCancelled || redisCancelled;
    }

    public record StockView(String eventId, String sku, long total, long sold, long live, Long previous, long target, boolean raised) {}

    /** Writes the authoritative total to PostgreSQL and primes the Redis counter (load-test preparation / event setup). */
    public void loadStock(String eventId, String sku, long quantity) {
        loadStock(eventId, sku, quantity, null);
    }

    /** {@code unitPrice == null} keeps the price loaded earlier (an item that never had one cannot be ordered). */
    public void loadStock(String eventId, String sku, long quantity, BigDecimal unitPrice) {
        tx.executeWithoutResult(st -> {
            buckets.load(eventId, sku, quantity);
            if (unitPrice != null) prices.save(eventId, sku, unitPrice);
        });
        prices.evict(eventId, sku);
        redis.loadStock(eventId, sku, quantity);
    }

    /**
     * Recomputes the Redis counter as {@code total - sold - live holds} from PostgreSQL (TS-054). {@code force=false}
     * only lowers an inflated counter (safe to run any time); {@code force=true} sets it exactly and should run
     * while traffic is quiet (a confirm between the PG read and the Lua call is counted twice -> counter too low,
     * never too high).
     */
    public StockView rebuildStock(String eventId, String sku, boolean force) {
        return rebuild(eventId, sku, force ? "force" : "clamp", -1);
    }

    private final java.util.concurrent.ConcurrentHashMap<String, Long> raiseCandidates = new java.util.concurrent.ConcurrentHashMap<>();

    /**
     * Repairs a counter that ended BELOW the seats PostgreSQL still has (E4d run1: counter 0, 11 seats unsold, "sold out"
     * answers). Raising is the one direction that can over-admit, so it is gated twice: (1) the target
     * {@code total - sold - live} must be identical on two consecutive passes (the watchdog interval apart), which rules
     * out a confirm sitting between its Redis step and its PostgreSQL commit; (2) the Lua script re-checks the target
     * against the first sighting and never sets more than the target. PostgreSQL's bucket cap stays the last defence.
     */
    public StockView raiseStockIfStable(String eventId, String sku) {
        String key = InventoryRedis.stockKey(eventId, sku);
        Long expected = raiseCandidates.get(key);
        StockView v = rebuild(eventId, sku, "raise", expected == null ? -1 : expected);
        if (v.raised()) {
            raiseCandidates.remove(key);
            meters.counter("inventory.stock.rebuilt", "mode", "raise").increment();
            log.warn("stock counter {}/{} raised: {} -> {} (total={}, sold={}, live holds={}): PostgreSQL has unsold seats Redis had lost",
                    eventId, sku, v.previous(), v.target(), v.total(), v.sold(), v.live());
        } else if (v.previous() != null && v.previous() >= 0 && v.previous() < v.target()) {
            raiseCandidates.put(key, v.target());   // first sighting (or the target moved): confirm on the next pass
        } else {
            raiseCandidates.remove(key);
        }
        return v;
    }

    private StockView rebuild(String eventId, String sku, String mode, long expectedTarget) {
        // Order matters: the holds PostgreSQL has as CONFIRMED are read BEFORE the totals. A confirm committing in between
        // leaves its hold counted live while already inside 'sold' (double count -> counter too low, the safe side);
        // the opposite order could leave it counted nowhere (counter too high).
        java.util.Map<String, String> holds = redis.holdMembers(eventId, sku);
        java.util.Set<String> soldInPg = holds.isEmpty() ? java.util.Set.of() : confirmedAmong(holds.keySet());
        long[] ts = buckets.totals(eventId, sku);
        if (ts == null) throw new ApiException(HttpStatus.NOT_FOUND, "STOCK_NOT_FOUND", "no authoritative stock row for " + eventId + "/" + sku);
        long total = ts[0];
        long sold = ts[1];
        InventoryRedis.Rebuilt rb = redis.rebuild(eventId, sku, total, sold, mode, expectedTarget, soldInPg);
        if (!"raise".equals(mode) && rb.previous() != rb.target() && (rb.previous() > rb.target() || rb.previous() < 0 || "force".equals(mode))) {
            log.warn("stock counter {}/{} rebuilt: {} -> {} (total={}, sold={}, live holds={}, lost-confirm holds ignored={}, mode={})",
                    eventId, sku, rb.previous(), rb.target(), total, sold, rb.live(), soldInPg.size(), mode);
            meters.counter("inventory.stock.rebuilt", "mode", mode).increment();
        }
        return new StockView(eventId, sku, total, sold, rb.live(), rb.previous() < 0 ? null : rb.previous(), rb.target(), rb.raised());
    }

    /** Which of these reservation ids PostgreSQL has as CONFIRMED (the sale is durable there). */
    private java.util.Set<String> confirmedAmong(java.util.Collection<String> ids) {
        List<String> found = jdbc.query("SELECT id::text FROM reservation WHERE id = ANY (?::uuid[]) AND status = 'CONFIRMED'",
                ps -> ps.setArray(1, ps.getConnection().createArrayOf("text", ids.toArray())),
                (rs, i) -> rs.getString(1));
        return new java.util.HashSet<>(found);
    }

    /** Status of a hold for callers that lost a confirm response: Redis first, PG as the durable fallback. */
    public String status(String reservationId) {
        Map<Object, Object> h = redis.reservation(reservationId);
        if (!h.isEmpty()) {
            String st = (String) h.get("status");
            if ("CONFIRMED".equals(st)) {
                // Redis flips to CONFIRMED BEFORE the PostgreSQL step. Report CONFIRMED only once the sale is durable;
                // otherwise a caller that lost the response would keep an order whose seat PG never recorded.
                if (!confirmedInPg(reservationId)) return "CONFIRMING";
            }
            return st;
        }
        var rows = jdbc.queryForList("SELECT status FROM reservation WHERE id = ?::uuid", String.class, reservationId);
        return rows.isEmpty() ? null : rows.get(0);
    }

    private boolean confirmedInPg(String reservationId) {
        Integer n = jdbc.queryForObject("SELECT count(*) FROM reservation WHERE id = ?::uuid AND status = 'CONFIRMED'", Integer.class, reservationId);
        return n != null && n > 0;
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
