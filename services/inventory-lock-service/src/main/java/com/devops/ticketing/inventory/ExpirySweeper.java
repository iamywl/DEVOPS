package com.devops.ticketing.inventory;

import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/**
 * Reclaims expired reservations from the {@code resv:expiry} ZSET. Runs on every replica: the Lua sweep is
 * atomic and ZREM-gated, so each expired hold is restored exactly once no matter how many sweepers race.
 */
@Component
public class ExpirySweeper {
    private static final Logger log = LoggerFactory.getLogger(ExpirySweeper.class);
    private final InventoryRedis redis;
    private final InventoryProperties props;
    private final Counter restored;

    public ExpirySweeper(InventoryRedis redis, InventoryProperties props, MeterRegistry meters) {
        this.redis = redis;
        this.props = props;
        this.restored = meters.counter("inventory.expired.restored");
    }

    @Scheduled(fixedDelayString = "${inventory.sweep-interval-ms:1000}")
    public void sweep() {
        try {
            List<String> ids;
            do {
                ids = redis.sweep(props.sweepBatch());
                if (!ids.isEmpty()) {
                    restored.increment(ids.size());
                    log.info("restored stock of {} expired reservation(s)", ids.size());
                }
            } while (ids.size() >= props.sweepBatch());
        } catch (RuntimeException e) {
            log.warn("sweep failed: {}", e.toString());
        }
    }
}
