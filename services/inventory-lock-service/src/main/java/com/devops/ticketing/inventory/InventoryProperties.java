package com.devops.ticketing.inventory;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "inventory")
public record InventoryProperties(
        Duration reservationTtl,
        Duration hashGrace,
        Duration confirmedRetention,
        Duration lockWait,
        long sweepIntervalMs,
        int sweepBatch) {}
