package com.devops.ticketing.order;

import com.devops.ticketing.common.event.EventEnvelope;
import com.devops.ticketing.common.event.Topics;
import com.devops.ticketing.common.idempotency.Hashes;
import com.devops.ticketing.common.outbox.OutboxRepository;
import com.devops.ticketing.common.trace.Traceparents;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.tracing.Tracer;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * Order placement flow (Saga orchestrated by this service, compensation by events):
 *
 * <pre>
 *  claim Idempotency-Key ──► reserve stock ──► charge (mock) ──► confirm stock ──► TX{ order + payment + outbox + key=COMPLETED }
 *       │ same key/other body: 422        │ 409 sold out                │ confirm failed: refund
 *       │                                 │ wrong amount: 422 (no hold, no charge)
 *       │ concurrent same key: wait/replay                              └─ payment.failed event ──► inventory releases the hold
 * </pre>
 * The final write is ONE local transaction: order row, payment row, outbox rows and the idempotency
 * completion commit together or not at all. Kafka publication happens later via the outbox relay.
 *
 * <p>TS-146, every way out that does not hand over a ticket: {@link #beginRefund} commits REFUNDING, then the provider
 * cancels, then the final transaction writes REFUNDED. A crash at any point is resumed by the retry. Payment moves are
 * compare-and-set (INITIATED -> SUCCEEDED | FAILED | REFUNDING -> REFUNDED), so an execution that was taken over can
 * neither refund a PAID order nor mark a refunded one PAID; it returns the winner's result.
 */
@Service
public class OrderService {
    private static final Logger log = LoggerFactory.getLogger(OrderService.class);

    public record Outcome(int status, String body, boolean replay, Integer retryAfterSeconds) {}

    private final IdempotencyStore idempotency;
    private final InventoryClient inventory;
    private final PaymentGateway gateway;
    private final JdbcTemplate jdbc;
    private final TransactionTemplate tx;
    private final OutboxRepository outbox;
    private final ObjectMapper mapper;
    private final OrderProperties props;
    private final MeterRegistry meters;
    private final Tracer tracer;

    public OrderService(IdempotencyStore idempotency, InventoryClient inventory, PaymentGateway gateway, JdbcTemplate jdbc,
                        TransactionTemplate tx, OutboxRepository outbox, ObjectMapper mapper, OrderProperties props,
                        MeterRegistry meters, ObjectProvider<Tracer> tracer) {
        this.idempotency = idempotency;
        this.inventory = inventory;
        this.gateway = gateway;
        this.jdbc = jdbc;
        this.tx = tx;
        this.outbox = outbox;
        this.mapper = mapper;
        this.props = props;
        this.meters = meters;
        this.tracer = tracer.getIfAvailable();
    }

    public static UUID orderIdFor(String idempotencyKey) {
        return Hashes.deterministicUuid("order|" + idempotencyKey);
    }

    public Outcome place(String key, OrderRequest req) {
        String hash = req.hash();
        long deadline = System.nanoTime() + props.idempotency().waitTimeout().toNanos();
        while (true) {
            IdempotencyStore.Stored s = idempotency.claim(key, hash);
            switch (s.claim()) {
                case MISMATCH -> {
                    meters.counter("orders.placed", "result", "idempotency_mismatch").increment();
                    return new Outcome(422, error("IDEMPOTENCY_KEY_REUSED", "Idempotency-Key was already used with a different request body"), false, null);
                }
                case COMPLETED -> {
                    // finished without a ticket, yet a payment may still be open (rows from before TS-146, or a taken-over
                    // execution that died after charging). Normally this matches no row.
                    if (s.responseStatus() != 201) refundOpenPayment(key, req, orderIdFor(key), "SOLD_OUT");
                    meters.counter("orders.placed", "result", "replay").increment();
                    return new Outcome(s.responseStatus(), s.responseBody(), true, null);
                }
                case IN_PROGRESS -> {
                    if (System.nanoTime() >= deadline) {
                        return new Outcome(409, error("REQUEST_IN_PROGRESS", "a request with this Idempotency-Key is still being processed"), false, 1);
                    }
                    sleep(props.idempotency().pollInterval().toMillis());
                }
                case ACQUIRED -> {
                    return execute(key, req);
                }
            }
        }
    }

    private Outcome execute(String key, OrderRequest req) {
        UUID orderId = orderIdFor(key);
        try {
            InventoryClient.Reservation reservation;
            try {
                reservation = inventory.reserve(req.eventId(), req.sku(), req.quantity(), orderId.toString(),
                        req.amount(), req.currencyOrDefault());
            } catch (InventoryClient.SoldOutException e) {
                // an earlier attempt may have charged before it died; its hold is gone, so the money goes back (TS-146)
                boolean refunded = beginRefund(key, req, orderId, "SOLD_OUT");
                if (refunded) gateway.refund(orderId.toString());
                return finish(key, req, orderId, null, "SOLD_OUT", null, null, 409, soldOutBody(req, orderId), refunded);
            } catch (InventoryClient.PriceRejectedException e) {
                if (beginRefund(key, req, orderId, e.code())) { // charged by an earlier attempt, then the price changed
                    gateway.refund(orderId.toString());
                    return finish(key, req, orderId, holdIdOf(req, orderId),
                            "PAYMENT_FAILED", null, e.code(), 402, failedBody(orderId, e.code()), true);
                }
                Outcome previous = existing(key, req, orderId);
                if (previous != null) return previous;
                idempotency.discard(key); // nothing was held or charged: the client may correct the amount and reuse the key
                meters.counter("orders.placed", "result", e.code().toLowerCase()).increment();
                return new Outcome(422, error(e.code(), "PRICE_NOT_SET".equals(e.code())
                        ? "this item has no price and cannot be ordered" : "amount does not match the item price"), false, null);
            }

            // payment intent row (unique order_id): a crash/retry can never create a second payment record.
            // 0 rows = this order was here before: finished (key purged after 24 h) or interrupted
            int started = jdbc.update("INSERT INTO payments(order_id, amount, status, idempotency_key, request) SELECT ?, ?, 'INITIATED', ?, ? "
                    + "WHERE NOT EXISTS (SELECT 1 FROM orders WHERE id = ?) ON CONFLICT (order_id) DO NOTHING",
                    orderId, req.amount(), key, json(req), orderId);
            if (started == 0) {
                Outcome previous = existing(key, req, orderId);
                if (previous != null) return previous;
                touchOpenPayment(key, req, orderId);
                List<String> refunding = jdbc.queryForList("SELECT failure_reason FROM payments WHERE order_id = ? AND status = 'REFUNDING'",
                        String.class, orderId);
                if (!refunding.isEmpty()) { // an earlier attempt decided to refund: finish that, never charge again
                    String reason = refunding.get(0);
                    gateway.refund(orderId.toString());
                    return finish(key, req, orderId, reservation.reservationId(), "PAYMENT_FAILED", null, reason, 402,
                            failedBody(orderId, reason), true);
                }
            }
            PaymentGateway.Result pay = gateway.charge(orderId.toString(), req.amount());

            String failure = null;
            boolean refunded = false;
            if (pay.success()) {
                try {
                    inventory.confirm(reservation.reservationId());
                } catch (InventoryClient.HoldLostException e) {
                    failure = e.reason().failureReason();
                    meters.counter("orders.hold_lost", "reason", e.reason().metricTag()).increment();
                } catch (InventoryClient.UnavailableException e) {
                    // UNCERTAIN: the confirm may have been applied and only the response lost (TS-053). Ask before refunding.
                    String st = inventory.statusOrNull(reservation.reservationId());
                    if ("CONFIRMED".equals(st)) {
                        meters.counter("orders.confirm.uncertain", "resolved", "confirmed").increment();
                        log.warn("order {} confirm response lost but reservation is CONFIRMED: keeping the order", orderId);
                    } else {
                        meters.counter("orders.confirm.uncertain", "resolved", "refund").increment();
                        failure = "INVENTORY_CONFIRM_FAILED";
                    }
                }
                if (failure != null) {
                    if (!beginRefund(key, req, orderId, failure)) return superseded(key, req, orderId);
                    gateway.refund(orderId.toString()); // never keep money for a ticket we cannot guarantee
                    refunded = true;
                    log.warn("order {} refunded: {}", orderId, failure);
                }
            } else {
                failure = pay.failureReason();
            }

            if (failure == null) {
                return finish(key, req, orderId, reservation.reservationId(), "PAID", pay.gatewayRef(), null, 201,
                        okBody(orderId, "PAID", req, reservation.reservationId()), false);
            }
            return finish(key, req, orderId, reservation.reservationId(), "PAYMENT_FAILED", pay.gatewayRef(), failure, 402,
                    failedBody(orderId, failure), refunded);
        } catch (InventoryClient.UnavailableException e) {
            idempotency.release(key, orderId); // transient: let the client retry with the same key
            touchOpenPayment(key, req, orderId);
            meters.counter("orders.placed", "result", "inventory_unavailable").increment();
            return new Outcome(503, error("INVENTORY_UNAVAILABLE", "inventory service unavailable, retry with the same Idempotency-Key"), false, 2);
        } catch (RuntimeException e) {
            log.error("order {} failed unexpectedly", orderId, e);
            idempotency.release(key, orderId);
            throw e;
        }
    }

    /** MISMATCH: the key now belongs to another request body. Never refunded automatically: someone has to look. */
    public enum Abandoned { REFUNDED, ALREADY_FINISHED, BUSY, MISMATCH }

    /**
     * Ends an order whose client never retried: refund, PAYMENT_FAILED, seat given back. It never completes the purchase -
     * the customer saw an error long ago and may have bought again under another key. The key is claimed first, so this
     * cannot run beside a retry, nor twice on two pods.
     */
    public Abandoned abandon(String key, OrderRequest req) {
        UUID orderId = orderIdFor(key);
        IdempotencyStore.Claim claim = idempotency.claim(key, req.hash()).claim();
        if (claim == IdempotencyStore.Claim.COMPLETED) {
            return existing(key, req, orderId) == null ? Abandoned.BUSY : Abandoned.ALREADY_FINISHED; // refunds an open payment
        }
        if (claim == IdempotencyStore.Claim.MISMATCH) {
            log.warn("order {} has an open payment but its key was reused with another body: refund it by hand", orderId);
            return Abandoned.MISMATCH;
        }
        if (claim != IdempotencyStore.Claim.ACQUIRED) return Abandoned.BUSY;
        try {
            if (existing(key, req, orderId) != null) return Abandoned.ALREADY_FINISHED;
            if (!beginRefund(key, req, orderId, "ORDER_ABANDONED")) return Abandoned.BUSY;
            gateway.refund(orderId.toString());
            Outcome o = finish(key, req, orderId, holdIdOf(req, orderId), "PAYMENT_FAILED", null, "ORDER_ABANDONED", 402,
                    failedBody(orderId, "ORDER_ABANDONED"), true);
            return o.replay() ? Abandoned.ALREADY_FINISHED : Abandoned.REFUNDED;
        } catch (RuntimeException e) {
            idempotency.release(key, orderId);
            throw e;
        }
    }

    /**
     * The client is back for an interrupted order: restart the wait of {@link AbandonedOrderRecovery}, and make a row
     * written by a version before V4 (no key) recoverable from now on.
     */
    private void touchOpenPayment(String key, OrderRequest req, UUID orderId) {
        jdbc.update("UPDATE payments SET idempotency_key = COALESCE(idempotency_key, ?), request = COALESCE(request, ?), updated_at = now() "
                + "WHERE order_id = ? AND status IN ('INITIATED', 'REFUNDING')", key, json(req), orderId);
    }

    /** Commits the decision to refund before the provider is called. false = no open payment (none, or already settled). */
    private boolean beginRefund(String key, OrderRequest req, UUID orderId, String reason) {
        boolean open = jdbc.update("UPDATE payments SET status = 'REFUNDING', failure_reason = COALESCE(failure_reason, ?), "
                + "idempotency_key = COALESCE(idempotency_key, ?), request = COALESCE(request, ?), updated_at = now() "
                + "WHERE order_id = ? AND status IN ('INITIATED', 'REFUNDING')", reason, key, json(req), orderId) == 1;
        if (open) meters.counter("orders.refund.started", "reason", reason.toLowerCase()).increment();
        return open;
    }

    /**
     * The order ended without a ticket but its payment is open: refund it. REFUNDED and payment.failed commit together,
     * because the execution that charged may also have confirmed a seat, and only that event gives the seat back.
     */
    private void refundOpenPayment(String key, OrderRequest req, UUID orderId, String reason) {
        if (!beginRefund(key, req, orderId, reason)) return;
        gateway.refund(orderId.toString());
        String traceparent = Traceparents.current(tracer);
        tx.executeWithoutResult(t -> {
            int settled = jdbc.update("UPDATE payments SET status = 'REFUNDED', updated_at = now() WHERE order_id = ? AND status = 'REFUNDING'", orderId);
            if (settled == 1) savePaymentFailed(basePayload(req, orderId, holdIdOf(req, orderId)), orderId, reason, traceparent);
        });
        log.warn("order {} had an open payment without a ticket: refunded ({})", orderId, reason);
    }

    private static String holdIdOf(OrderRequest req, UUID orderId) {
        return InventoryClient.reservationIdFor(orderId.toString(), req.eventId(), req.sku());
    }

    private static Map<String, Object> basePayload(OrderRequest req, UUID orderId, String reservationId) {
        Map<String, Object> base = new LinkedHashMap<>();
        base.put("orderId", orderId.toString());
        base.put("eventId", req.eventId());
        base.put("sku", req.sku());
        base.put("quantity", req.quantity());
        base.put("amount", req.amount().setScale(2, RoundingMode.HALF_UP));
        base.put("currency", req.currencyOrDefault());
        base.put("userId", req.userId());
        base.put("reservationId", reservationId);
        return base;
    }

    private void savePaymentFailed(Map<String, Object> base, UUID orderId, String reason, String traceparent) {
        Map<String, Object> failed = new LinkedHashMap<>(base);
        failed.put("reason", reason);
        outbox.save(Topics.PAYMENT_FAILED, event(Topics.PAYMENT_FAILED, "PaymentFailed", orderId, traceparent, failed));
    }

    /** Another execution of this order got further: hand out its result, or ask the client to come back for it. */
    private Outcome superseded(String key, OrderRequest req, UUID orderId) {
        Outcome previous = existing(key, req, orderId);
        return previous != null ? previous
                : new Outcome(409, error("REQUEST_IN_PROGRESS", "a request with this Idempotency-Key is still being processed"), false, 1);
    }

    /** The result of an order that is already finished, or null. The order row outlives the idempotency key (24 h). */
    private Outcome existing(String key, OrderRequest req, UUID orderId) {
        var rows = jdbc.queryForList("SELECT event_id, sku, quantity, amount, currency, user_id, status, reservation_id, failure_reason "
                + "FROM orders WHERE id = ?", orderId);
        if (rows.isEmpty()) return null;
        var o = rows.get(0);
        var stored = new OrderRequest((String) o.get("event_id"), (String) o.get("sku"), ((Number) o.get("quantity")).intValue(),
                (BigDecimal) o.get("amount"), ((String) o.get("currency")).trim(), (String) o.get("user_id"));
        var asked = new OrderRequest(req.eventId(), req.sku(), req.quantity(), req.amount().setScale(2, RoundingMode.HALF_UP),
                req.currencyOrDefault(), req.userId());
        if (!stored.hash().equals(asked.hash())) {
            idempotency.discard(key);
            meters.counter("orders.placed", "result", "idempotency_mismatch").increment();
            return new Outcome(422, error("IDEMPOTENCY_KEY_REUSED", "Idempotency-Key was already used with a different request body"), false, null);
        }
        String status = (String) o.get("status");
        String reason = (String) o.get("failure_reason");
        if (!"PAID".equals(status)) refundOpenPayment(key, stored, orderId, status);
        meters.counter("orders.placed", "result", "replay").increment();
        IdempotencyStore.Stored s = idempotency.load(key);
        if (s != null && s.claim() == IdempotencyStore.Claim.COMPLETED) return new Outcome(s.responseStatus(), s.responseBody(), true, null);
        int http = switch (status) { case "PAID" -> 201; case "SOLD_OUT" -> 409; default -> 402; };
        String body = switch (status) {
            case "PAID" -> okBody(orderId, "PAID", stored, String.valueOf(o.get("reservation_id")));
            case "SOLD_OUT" -> soldOutBody(stored, orderId);
            default -> failedBody(orderId, String.valueOf(reason));
        };
        idempotency.complete(key, req.hash(), http, body, orderId);
        return new Outcome(http, body, true, null);
    }

    /** Rolls the final transaction back: the order row or the payment was already settled by another execution. */
    private static final class SupersededException extends RuntimeException {}

    /** The single local transaction: order + payment + outbox + idempotency completion. */
    private Outcome finish(String key, OrderRequest req, UUID orderId, String reservationId, String status, String gatewayRef,
                           String failureReason, int httpStatus, String responseBody, boolean refunded) {
        String traceparent = Traceparents.current(tracer);
        try {
            tx.executeWithoutResult(t -> {
                int inserted = jdbc.update("INSERT INTO orders(id, event_id, sku, quantity, amount, currency, user_id, status, reservation_id, "
                                + "failure_reason, idempotency_key) VALUES (?,?,?,?,?,?,?,?,?::uuid,?,?) ON CONFLICT (id) DO NOTHING",
                        orderId, req.eventId(), req.sku(), req.quantity(), req.amount(), req.currencyOrDefault(), req.userId(),
                        status, reservationId, failureReason, key);
                if (inserted == 0) throw new SupersededException();
                if (refunded || !"SOLD_OUT".equals(status)) {
                    int settled = jdbc.update("UPDATE payments SET status = ?, gateway_ref = ?, failure_reason = COALESCE(failure_reason, ?), "
                                    + "updated_at = now() WHERE order_id = ? AND status = ?",
                            "PAID".equals(status) ? "SUCCEEDED" : refunded ? "REFUNDED" : "FAILED", gatewayRef, failureReason, orderId,
                            refunded ? "REFUNDING" : "INITIATED");
                    if (settled == 0) throw new SupersededException();
                }
                if (!"SOLD_OUT".equals(status)) {
                    Map<String, Object> base = basePayload(req, orderId, reservationId);
                    outbox.save(Topics.ORDER_CREATED, event(Topics.ORDER_CREATED, "OrderCreated", orderId, traceparent, base));
                    if ("PAID".equals(status)) {
                        Map<String, Object> paid = new LinkedHashMap<>(base);
                        paid.put("paymentRef", gatewayRef);
                        paid.put("paidAt", Instant.now().toString());
                        outbox.save(Topics.ORDER_PAID, event(Topics.ORDER_PAID, "OrderPaid", orderId, traceparent, paid));
                    } else {
                        savePaymentFailed(base, orderId, failureReason, traceparent);
                    }
                } else if (refunded) { // a taken-over execution may hold or have confirmed a seat for this order: give it back
                    savePaymentFailed(basePayload(req, orderId, holdIdOf(req, orderId)), orderId, "SOLD_OUT", traceparent);
                }
                idempotency.complete(key, req.hash(), httpStatus, responseBody, orderId);
            });
        } catch (SupersededException | DuplicateKeyException e) {
            // a taken-over (zombie) execution lost the race against the winner's commit: serve the winner's result
            return superseded(key, req, orderId);
        }
        meters.counter("orders.placed", "result", status.toLowerCase()).increment();
        return new Outcome(httpStatus, responseBody, false, null);
    }

    private static EventEnvelope event(String topic, String type, UUID orderId, String traceparent, Object payload) {
        // deterministic event id: re-execution of the same order can never emit a "different" event
        return EventEnvelope.of(Hashes.deterministicUuid(topic + "|" + orderId), type, orderId.toString(), traceparent, payload);
    }

    public String findOrderJson(UUID orderId) {
        var rows = jdbc.queryForList("SELECT id, event_id, sku, quantity, amount, currency, user_id, status, reservation_id, "
                + "failure_reason, created_at FROM orders WHERE id = ?", orderId);
        if (rows.isEmpty()) return null;
        try {
            Map<String, Object> r = new LinkedHashMap<>();
            var row = rows.get(0);
            r.put("orderId", row.get("id").toString());
            r.put("eventId", row.get("event_id"));
            r.put("sku", row.get("sku"));
            r.put("quantity", row.get("quantity"));
            r.put("amount", row.get("amount"));
            r.put("currency", String.valueOf(row.get("currency")).trim());
            r.put("userId", row.get("user_id"));
            r.put("status", row.get("status"));
            r.put("failureReason", row.get("failure_reason"));
            r.put("createdAt", ((java.sql.Timestamp) row.get("created_at")).toInstant().toString());
            return mapper.writeValueAsString(r);
        } catch (com.fasterxml.jackson.core.JsonProcessingException e) {
            throw new IllegalStateException(e);
        }
    }

    private String okBody(UUID orderId, String status, OrderRequest req, String reservationId) {
        return json(Map.of("orderId", orderId.toString(), "status", status, "eventId", req.eventId(), "sku", req.sku(),
                "quantity", req.quantity(), "amount", req.amount()));
    }

    private String soldOutBody(OrderRequest req, UUID orderId) {
        return error("SOLD_OUT", "no stock available for " + req.eventId() + "/" + req.sku(), orderId);
    }

    private String failedBody(UUID orderId, String reason) {
        return json(Map.of("orderId", orderId.toString(), "status", "PAYMENT_FAILED", "code", "PAYMENT_FAILED", "reason", reason));
    }

    private String error(String code, String message) {
        return json(Map.of("code", code, "message", message));
    }

    private String error(String code, String message, UUID orderId) {
        return json(Map.of("code", code, "message", message, "orderId", orderId.toString()));
    }

    private String json(Object o) {
        try {
            return mapper.writeValueAsString(o);
        } catch (com.fasterxml.jackson.core.JsonProcessingException e) {
            throw new IllegalStateException(e);
        }
    }

    private static void sleep(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
