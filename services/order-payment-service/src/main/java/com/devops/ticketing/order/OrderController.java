package com.devops.ticketing.order;

import com.devops.ticketing.common.web.ApiException;
import com.devops.ticketing.common.web.Ids;
import jakarta.validation.Valid;
import java.util.UUID;
import java.util.regex.Pattern;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/orders")
public class OrderController {
    private static final Pattern KEY = Pattern.compile("[\\x21-\\x7E]{1,128}");

    private final OrderService service;

    public OrderController(OrderService service) {
        this.service = service;
    }

    @PostMapping
    public ResponseEntity<String> create(@RequestHeader(value = "Idempotency-Key", required = false) String key,
                                         @Valid @RequestBody OrderRequest request) {
        if (key == null || !KEY.matcher(key).matches()) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "IDEMPOTENCY_KEY_REQUIRED",
                    "header Idempotency-Key (1-128 printable ASCII chars) is required");
        }
        OrderService.Outcome o = service.place(key, request);
        ResponseEntity.BodyBuilder b = ResponseEntity.status(o.status()).contentType(MediaType.APPLICATION_JSON);
        if (o.replay()) b.header("Idempotent-Replay", "true");
        if (o.retryAfterSeconds() != null) b.header(HttpHeaders.RETRY_AFTER, Integer.toString(o.retryAfterSeconds()));
        return b.body(o.body());
    }

    @GetMapping("/{orderId}")
    public ResponseEntity<String> get(@PathVariable String orderId) {
        UUID id = Ids.uuid(orderId, "orderId");
        String json = service.findOrderJson(id);
        if (json == null) throw new ApiException(HttpStatus.NOT_FOUND, "ORDER_NOT_FOUND", "order not found");
        return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body(json);
    }
}
