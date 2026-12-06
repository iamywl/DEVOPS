package com.devops.ticketing.catalog.cache;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * @param l1Ttl         in-process L1 TTL (adds at most this much staleness on top of {@code ttl}); {@code 0s} disables L1
 * @param l1JitterRatio +-ratio applied to l1Ttl per entry
 * @param l1MaxEntries  L1 entry bound
 * @param l1MaxBytes    L1 total body bytes bound
 */
@ConfigurationProperties(prefix = "catalog.cache")
public record CacheProperties(
        Duration ttl,
        Duration negativeTtl,
        double jitterRatio,
        double beta,
        Duration lockTtl,
        Duration waitTimeout,
        Duration waitPoll,
        int fallbackConcurrency,
        Duration l1Ttl,
        double l1JitterRatio,
        int l1MaxEntries,
        long l1MaxBytes) {
    public CacheProperties {
        if (l1Ttl == null) l1Ttl = Duration.ofSeconds(1);
        if (l1MaxEntries <= 0) l1MaxEntries = 2048;
        if (l1MaxBytes <= 0) l1MaxBytes = 32L * 1024 * 1024;
    }
}
