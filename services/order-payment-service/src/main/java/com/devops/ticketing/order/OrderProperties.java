package com.devops.ticketing.order;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "orders")
public record OrderProperties(Inventory inventory, Idempotency idempotency) {
    public record Inventory(String baseUrl, Duration connectTimeout, Duration readTimeout) {}

    public record Idempotency(Duration waitTimeout, Duration pollInterval, Duration staleAfter, Duration retention) {}
}
