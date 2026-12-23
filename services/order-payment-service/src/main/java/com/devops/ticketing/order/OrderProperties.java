package com.devops.ticketing.order;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "orders")
public record OrderProperties(Inventory inventory, Idempotency idempotency, Recovery recovery) {
    public record Inventory(String baseUrl, Duration connectTimeout, Duration readTimeout) {}

    /** {@code after}: how long a payment may stay open before the customer is considered gone. */
    public record Recovery(Duration after, int batchSize) {}

    public record Idempotency(Duration waitTimeout, Duration pollInterval, Duration staleAfter, Duration retention) {}
}
