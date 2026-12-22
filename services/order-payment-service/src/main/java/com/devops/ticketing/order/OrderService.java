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
import java.time.Instant;
import java.util.LinkedHashMap;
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
                return finish(key, req, orderId, null, "SOLD_OUT", null, null, 409,
                        error("SOLD_OUT", "no stock available for " + req.eventId() + "/" + req.sku(), orderId), false);
            } catch (InventoryClient.PriceRejectedException e) {
                idempotency.release(key); // nothing was held or charged: the client may correct the amount and reuse the key
                meters.counter("orders.placed", "result", e.code().toLowerCase()).increment();
                return new Outcome(422, error(e.code(), "PRICE_NOT_SET".equals(e.code())
                        ? "this item has no price and cannot be ordered" : "amount does not match the item price"), false, null);
            }

            // payment intent row (unique order_id): a crash/retry can never create a second payment record
            jdbc.update("INSERT INTO payments(order_id, amount, status) VALUES (?, ?, 'INITIATED') ON CONFLICT (order_id) DO NOTHING",
                    orderId, req.amount());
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
                    gateway.refund(pay.gatewayRef()); // never keep money for a ticket we cannot guarantee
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
            idempotency.release(key); // transient: let the client retry with the same key
            meters.counter("orders.placed", "result", "inventory_unavailable").increment();
            return new Outcome(503, error("INVENTORY_UNAVAILABLE", "inventory service unavailable, retry with the same Idempotency-Key"), false, 2);
        } catch (RuntimeException e) {
            log.error("order {} failed unexpectedly", orderId, e);
            idempotency.release(key);
            throw e;
        }
    }

    /** The single local transaction: order + payment + outbox + idempotency completion. */
    private Outcome finish(String key, OrderRequest req, UUID orderId, String reservationId, String status, String gatewayRef,
                           String failureReason, int httpStatus, String responseBody, boolean refunded) {
        String traceparent = Traceparents.current(tracer);
        try {
            tx.executeWithoutResult(t -> {
                jdbc.update("INSERT INTO orders(id, event_id, sku, quantity, amount, currency, user_id, status, reservation_id, "
                                + "failure_reason, idempotency_key) VALUES (?,?,?,?,?,?,?,?,?::uuid,?,?) ON CONFLICT (id) DO NOTHING",
                        orderId, req.eventId(), req.sku(), req.quantity(), req.amount(), req.currencyOrDefault(), req.userId(),
                        status, reservationId, failureReason, key);
                if (!"SOLD_OUT".equals(status)) {
                    jdbc.update("UPDATE payments SET status = ?, gateway_ref = ?, failure_reason = ?, updated_at = now() WHERE order_id = ?",
                            "PAID".equals(status) ? "SUCCEEDED" : refunded ? "REFUNDED" : "FAILED", gatewayRef, failureReason, orderId);
                    Map<String, Object> base = new LinkedHashMap<>();
                    base.put("orderId", orderId.toString());
                    base.put("eventId", req.eventId());
                    base.put("sku", req.sku());
                    base.put("quantity", req.quantity());
                    base.put("amount", req.amount().setScale(2, java.math.RoundingMode.HALF_UP));
                    base.put("currency", req.currencyOrDefault());
                    base.put("userId", req.userId());
                    base.put("reservationId", reservationId);
                    outbox.save(Topics.ORDER_CREATED, event(Topics.ORDER_CREATED, "OrderCreated", orderId, traceparent, base));
                    if ("PAID".equals(status)) {
                        Map<String, Object> paid = new LinkedHashMap<>(base);
                        paid.put("paymentRef", gatewayRef);
                        paid.put("paidAt", Instant.now().toString());
                        outbox.save(Topics.ORDER_PAID, event(Topics.ORDER_PAID, "OrderPaid", orderId, traceparent, paid));
                    } else {
                        Map<String, Object> failed = new LinkedHashMap<>(base);
                        failed.put("reason", failureReason);
                        outbox.save(Topics.PAYMENT_FAILED, event(Topics.PAYMENT_FAILED, "PaymentFailed", orderId, traceparent, failed));
                    }
                }
                idempotency.complete(key, req.hash(), httpStatus, responseBody, orderId);
            });
        } catch (DuplicateKeyException e) {
            // a taken-over (zombie) execution lost the race against the winner's commit: serve the winner's result
            IdempotencyStore.Stored stored = idempotency.load(key);
            if (stored != null && stored.claim() == IdempotencyStore.Claim.COMPLETED) {
                return new Outcome(stored.responseStatus(), stored.responseBody(), true, null);
            }
            throw e;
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
