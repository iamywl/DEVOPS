package com.devops.ticketing.inventory;

import com.devops.ticketing.common.web.Ids;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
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
import org.springframework.web.bind.annotation.RestController;

/** Internal API (never routed by edge-gateway). */
@RestController
@RequestMapping("/internal/inventory")
public class InventoryController {

    public record ReserveRequest(@NotBlank String eventId, @NotBlank String sku, @Min(1) @Max(100) int quantity,
                                 @NotBlank String orderId) {}

    public record ReserveResponse(String reservationId, Instant expiresAt) {}

    public record StockRequest(@NotBlank String eventId, @NotBlank String sku, @Min(0) @Max(100_000_000) long quantity) {}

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
        ReservationService.Reservation r = service.reserve(req.eventId(), req.sku(), req.quantity(), req.orderId());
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
        jdbc.update("INSERT INTO inventory_item(event_id, sku, total_quantity, sold_quantity) VALUES (?,?,?,0) "
                + "ON CONFLICT (event_id, sku) DO UPDATE SET total_quantity = EXCLUDED.total_quantity, sold_quantity = 0, updated_at = now()",
                req.eventId(), req.sku(), req.quantity());
        redis.loadStock(req.eventId(), req.sku(), req.quantity());
        return new StockResponse(req.eventId(), req.sku(), req.quantity());
    }

    @GetMapping("/stock/{eventId}/{sku}")
    public StockResponse stock(@PathVariable String eventId, @PathVariable String sku) {
        Ids.safe(eventId, "eventId");
        Ids.safe(sku, "sku");
        return new StockResponse(eventId, sku, redis.availableStock(eventId, sku));
    }
}
