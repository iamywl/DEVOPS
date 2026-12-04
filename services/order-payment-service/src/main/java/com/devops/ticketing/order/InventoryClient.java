package com.devops.ticketing.order;

import io.github.resilience4j.circuitbreaker.CallNotPermittedException;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.retry.Retry;
import java.net.http.HttpClient;
import java.time.Instant;
import java.util.Map;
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

    /** reservation id unknown/expired/already released: the hold is gone, payment must be undone. */
    public static class HoldLostException extends RuntimeException {
        public HoldLostException(String m) { super(m); }
    }

    public static class UnavailableException extends RuntimeException {
        public UnavailableException(String m, Throwable cause) { super(m, cause); }
    }

    public record Reservation(String reservationId, Instant expiresAt) {}

    private final RestClient client;
    private final CircuitBreaker breaker;
    private final Retry retry;

    public InventoryClient(RestClient.Builder builder, OrderProperties props, CircuitBreaker inventoryBreaker, Retry inventoryRetry) {
        HttpClient http = HttpClient.newBuilder().connectTimeout(props.inventory().connectTimeout()).build();
        JdkClientHttpRequestFactory rf = new JdkClientHttpRequestFactory(http);
        rf.setReadTimeout(props.inventory().readTimeout());
        this.client = builder.baseUrl(props.inventory().baseUrl()).requestFactory(rf).build();
        this.breaker = inventoryBreaker;
        this.retry = inventoryRetry;
    }

    public Reservation reserve(String eventId, String sku, int quantity, String orderId) {
        return call(() -> client.post().uri("/internal/inventory/reservations")
                .body(Map.of("eventId", eventId, "sku", sku, "quantity", quantity, "orderId", orderId))
                .exchange((req, res) -> {
                    HttpStatusCode s = res.getStatusCode();
                    if (s.value() == 409) throw new SoldOutException("sold out or reservation not active: " + eventId + "/" + sku);
                    if (s.is2xxSuccessful()) return res.bodyTo(Reservation.class);
                    throw new UnavailableException("inventory reserve -> HTTP " + s.value(), null);
                }));
    }

    public void confirm(String reservationId) {
        call(() -> client.post().uri("/internal/inventory/reservations/{id}/confirm", reservationId)
                .exchange((req, res) -> {
                    int s = res.getStatusCode().value();
                    if (s == 404 || s == 409) throw new HoldLostException("reservation " + reservationId + " cannot be confirmed (HTTP " + s + ")");
                    if (res.getStatusCode().is2xxSuccessful()) return Boolean.TRUE;
                    throw new UnavailableException("inventory confirm -> HTTP " + s, null);
                }));
    }

    private <T> T call(Supplier<T> s) {
        Supplier<T> guarded = Retry.decorateSupplier(retry, CircuitBreaker.decorateSupplier(breaker, s));
        try {
            return guarded.get();
        } catch (SoldOutException | HoldLostException | UnavailableException e) {
            throw e;
        } catch (CallNotPermittedException e) {
            throw new UnavailableException("inventory circuit open", e);
        } catch (RuntimeException e) { // I/O errors, timeouts
            throw new UnavailableException("inventory call failed: " + e.getMessage(), e);
        }
    }
}
