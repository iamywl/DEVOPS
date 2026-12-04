package com.devops.ticketing.catalog.cache;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "catalog.cache")
public record CacheProperties(
        Duration ttl,
        Duration negativeTtl,
        double jitterRatio,
        double beta,
        Duration lockTtl,
        Duration waitTimeout,
        Duration waitPoll,
        int fallbackConcurrency) {}
