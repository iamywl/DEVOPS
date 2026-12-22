package com.devops.ticketing.inventory;

import com.devops.ticketing.common.web.Ids;
import jakarta.validation.Valid;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.Digits;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import java.math.BigDecimal;
import java.time.Instant;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** Internal API (never routed by edge-gateway). */
@RestController
@RequestMapping("/internal/inventory")
public class InventoryController {

    public record ReserveRequest(@NotBlank String eventId, @NotBlank String sku, @Min(1) @Max(100) int quantity,
                                 @NotBlank String orderId, BigDecimal amount, String currency) {}

    public record ReserveResponse(String reservationId, Instant expiresAt) {}

    public record StockRequest(@NotBlank String eventId, @NotBlank String sku, @Min(0) @Max(100_000_000) long quantity,
                               @DecimalMin("0.01") @Digits(integer = 10, fraction = 2) BigDecimal unitPrice) {}

    public record StockResponse(String eventId, String sku, Long available) {}

    private final ReservationService service;
    private final InventoryRedis redis;
    private final JdbcTemplate jdbc;

    public InventoryController(ReservationService service, InventoryRedis redis, JdbcTemplate jdbc) {
        this.service = service;
        this.redis = redis;
        this.jdbc = jdbc;
    }

    @PostMapping("/reservations")
    public ResponseEntity<ReserveResponse> reserve(@Valid @RequestBody ReserveRequest req) {
        Ids.safe(req.eventId(), "eventId");
        Ids.safe(req.sku(), "sku");
        Ids.safe(req.orderId(), "orderId");
        ReservationService.Reservation r = service.reserve(req.eventId(), req.sku(), req.quantity(), req.orderId(),
                req.amount(), req.currency());
        return ResponseEntity.status(r.replay() ? HttpStatus.OK : HttpStatus.CREATED)
                .body(new ReserveResponse(r.reservationId(), r.expiresAt()));
    }

    @PostMapping("/reservations/{id}/confirm")
    public ResponseEntity<Void> confirm(@PathVariable String id) {
        Ids.uuid(id, "id");
        service.confirm(id);
        return ResponseEntity.ok().build();
    }

    @DeleteMapping("/reservations/{id}")
    public ResponseEntity<Void> release(@PathVariable String id) {
        Ids.uuid(id, "id");
        service.release(id);
        return ResponseEntity.noContent().build();
    }

    /** Load/reset stock (load-test preparation). Resets the counter; do not call while holds are outstanding. */
    @PostMapping("/stock")
    public StockResponse loadStock(@Valid @RequestBody StockRequest req) {
        Ids.safe(req.eventId(), "eventId");
        Ids.safe(req.sku(), "sku");
        service.loadStock(req.eventId(), req.sku(), req.quantity(), req.unitPrice());
        return new StockResponse(req.eventId(), req.sku(), req.quantity());
    }

    /**
     * Recomputes the Redis counter from PostgreSQL: total - sold - live holds (TS-054 recovery after a Redis failover).
     * {@code force=false} (default) only lowers an inflated counter; {@code force=true} sets it exactly.
     */
    @PostMapping("/stock/{eventId}/{sku}/rebuild")
    public ReservationService.StockView rebuild(@PathVariable String eventId, @PathVariable String sku,
                                                @RequestParam(defaultValue = "false") boolean force) {
        Ids.safe(eventId, "eventId");
        Ids.safe(sku, "sku");
        return service.rebuildStock(eventId, sku, force);
    }

    public record StatusResponse(String reservationId, String status) {}

    /** Lets the order service resolve an uncertain confirm (lost response) before it refunds (TS-053). */
    @GetMapping("/reservations/{id}")
    public StatusResponse status(@PathVariable String id) {
        Ids.uuid(id, "id");
        String st = service.status(id);
        if (st == null) throw new com.devops.ticketing.common.web.ApiException(HttpStatus.NOT_FOUND, "RESERVATION_NOT_FOUND", "reservation " + id + " not found");
        return new StatusResponse(id, st);
    }

    @GetMapping("/stock/{eventId}/{sku}")
    public StockResponse stock(@PathVariable String eventId, @PathVariable String sku) {
        Ids.safe(eventId, "eventId");
        Ids.safe(sku, "sku");
        return new StockResponse(eventId, sku, redis.availableStock(eventId, sku));
    }
}
