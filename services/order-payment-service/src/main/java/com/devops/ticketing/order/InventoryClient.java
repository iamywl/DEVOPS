package com.devops.ticketing.order;

import com.devops.ticketing.common.idempotency.Hashes;
import io.github.resilience4j.circuitbreaker.CallNotPermittedException;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.retry.Retry;
import java.math.BigDecimal;
import java.net.http.HttpClient;
import java.time.Instant;
import java.util.Map;
import java.util.concurrent.Executor;
import java.util.concurrent.Executors;
import java.util.function.Supplier;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

/**
 * Synchronous client for inventory-lock-service with timeouts, Retry (reserve/confirm are idempotent on the
 * server, so retrying is safe) and a CircuitBreaker. Business answers (409 sold out) are NOT breaker failures.
 */
@Component
public class InventoryClient {

    public static class SoldOutException extends RuntimeException {
        public SoldOutException(String m) { super(m); }
    }

    /** Why a confirm was refused. EXPIRED = the hold's TTL really elapsed; NOT_FOUND = the hold hash is gone (lost/evicted); NOT_ACTIVE = already released/cancelled/rejected/swept. */
    public enum HoldLostReason {
        CAPACITY_EXCEEDED("INVENTORY_CAPACITY_EXCEEDED"), EXPIRED("RESERVATION_EXPIRED"),
        NOT_FOUND("RESERVATION_NOT_FOUND"), NOT_ACTIVE("RESERVATION_NOT_ACTIVE");
        private final String failureReason;
        HoldLostReason(String failureReason) { this.failureReason = failureReason; }
        public String failureReason() { return failureReason; }
        public String metricTag() { return name().toLowerCase(); }
    }

    /** reservation id unknown/expired/already released: the hold is gone, payment must be undone. */
    public static class HoldLostException extends RuntimeException {
        private final HoldLostReason reason;
        public HoldLostException(String m) { this(m, HoldLostReason.NOT_ACTIVE); }
        public HoldLostException(String m, boolean capacityExceeded) { this(m, capacityExceeded ? HoldLostReason.CAPACITY_EXCEEDED : HoldLostReason.NOT_ACTIVE); }
        public HoldLostException(String m, HoldLostReason reason) { super(m); this.reason = reason; }
        public HoldLostReason reason() { return reason; }
        /** true when PostgreSQL (the authority on total seats) refused the sale, not a lost/expired hold. */
        public boolean capacityExceeded() { return reason == HoldLostReason.CAPACITY_EXCEEDED; }
    }

    public static class UnavailableException extends RuntimeException {
        public UnavailableException(String m, Throwable cause) { super(m, cause); }
    }

    /** The amount is not what the item costs, or the item has no price. No hold was taken. */
    public static class PriceRejectedException extends RuntimeException {
        private final String code;
        public PriceRejectedException(String code) { super(code); this.code = code; }
        public String code() { return code; }
    }

    record HoldStatus(String status) {}

    public record Reservation(String reservationId, Instant expiresAt) {}

    private final RestClient client;
    private final CircuitBreaker breaker;
    private final Retry retry;

    public InventoryClient(RestClient.Builder builder, OrderProperties props, CircuitBreaker inventoryBreaker, Retry inventoryRetry) {
        // TS-135: the default factory starts a platform thread per request body (3,125 thread starts in 80 s under load) and
        // the default client offers an h2c upgrade on every plain-HTTP call. Virtual threads and HTTP/1.1 avoid both.
        Executor executor = Executors.newVirtualThreadPerTaskExecutor();
        HttpClient http = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).executor(executor)
                .connectTimeout(props.inventory().connectTimeout()).build();
        JdkClientHttpRequestFactory rf = new JdkClientHttpRequestFactory(http, executor);
        rf.setReadTimeout(props.inventory().readTimeout());
        this.client = builder.baseUrl(props.inventory().baseUrl()).requestFactory(rf).build();
        this.breaker = inventoryBreaker;
        this.retry = inventoryRetry;
    }

    /** Same derivation as inventory-lock-service: the hold of an order can be named even when reserve did not return it. */
    static String reservationIdFor(String orderId, String eventId, String sku) {
        return Hashes.deterministicUuid(orderId + "|" + eventId + "|" + sku).toString();
    }

    public Reservation reserve(String eventId, String sku, int quantity, String orderId, BigDecimal amount, String currency) {
        return call(() -> client.post().uri("/internal/inventory/reservations")
                .body(Map.of("eventId", eventId, "sku", sku, "quantity", quantity, "orderId", orderId,
                        "amount", amount, "currency", currency))
                .exchange((req, res) -> {
                    HttpStatusCode s = res.getStatusCode();
                    if (s.value() == 409) throw new SoldOutException("sold out or reservation not active: " + eventId + "/" + sku);
                    if (s.value() == 422) {
                        String body = res.bodyTo(String.class);
                        throw new PriceRejectedException(body != null && body.contains("PRICE_NOT_SET") ? "PRICE_NOT_SET" : "PRICE_MISMATCH");
                    }
                    if (s.is2xxSuccessful()) return res.bodyTo(Reservation.class);
                    throw new UnavailableException("inventory reserve -> HTTP " + s.value(), null);
                }));
    }

    public void confirm(String reservationId) {
        call(() -> client.post().uri("/internal/inventory/reservations/{id}/confirm", reservationId)
                .exchange((req, res) -> {
                    int s = res.getStatusCode().value();
                    if (s == 404 || s == 409) {
                        String body = res.bodyTo(String.class);
                        throw new HoldLostException("reservation " + reservationId + " cannot be confirmed (HTTP " + s + ")",
                                classify(s, body));
                    }
                    if (res.getStatusCode().is2xxSuccessful()) return Boolean.TRUE;
                    throw new UnavailableException("inventory confirm -> HTTP " + s, null);
                }));
    }

    /** Maps the inventory service's machine-readable error code to the reason a hold was lost. */
    static HoldLostReason classify(int httpStatus, String body) {
        if (body != null) {
            if (body.contains("CAPACITY_EXCEEDED")) return HoldLostReason.CAPACITY_EXCEEDED;
            if (body.contains("RESERVATION_EXPIRED")) return HoldLostReason.EXPIRED;
            if (body.contains("RESERVATION_NOT_FOUND")) return HoldLostReason.NOT_FOUND;
            if (body.contains("RESERVATION_NOT_ACTIVE")) return HoldLostReason.NOT_ACTIVE;
        }
        return httpStatus == 404 ? HoldLostReason.NOT_FOUND : HoldLostReason.NOT_ACTIVE;
    }

    /**
     * Status of a hold ("RESERVED", "CONFIRMED", "RELEASED", "EXPIRED", "CANCELLED", "REJECTED") or null when it cannot
     * be determined (unknown reservation, inventory unreachable). Used only to resolve an UNCERTAIN confirm (TS-053);
     * a single attempt without Retry so the order path does not stall further.
     */
    public String statusOrNull(String reservationId) {
        try {
            return breaker.executeSupplier(() -> client.get().uri("/internal/inventory/reservations/{id}", reservationId)
                    .exchange((req, res) -> {
                        if (!res.getStatusCode().is2xxSuccessful()) return (String) null;
                        HoldStatus n = res.bodyTo(HoldStatus.class);
                        return n == null ? null : n.status();
                    }));
        } catch (RuntimeException e) {
            return null;
        }
    }

    private <T> T call(Supplier<T> s) {
        Supplier<T> guarded = Retry.decorateSupplier(retry, CircuitBreaker.decorateSupplier(breaker, s));
        try {
            return guarded.get();
        } catch (SoldOutException | HoldLostException | PriceRejectedException | UnavailableException e) {
            throw e;
        } catch (CallNotPermittedException e) {
            throw new UnavailableException("inventory circuit open", e);
        } catch (RuntimeException e) { // I/O errors, timeouts
            throw new UnavailableException("inventory call failed: " + e.getMessage(), e);
        }
    }
}
