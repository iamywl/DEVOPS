package com.devops.ticketing.queue;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.Size;

@Validated
@ConfigurationProperties(prefix = "queue")
public record QueueProperties(
        @Min(1) int admissionRate,
        @Min(100) long admissionIntervalMs,
        Duration tokenTtl,
        @Size(min = 32) String hmacSecret) {

    /** users admitted per scheduler tick */
    public int admitPerTick() {
        return (int) Math.max(1, Math.round(admissionRate * (admissionIntervalMs / 1000.0)));
    }
}
