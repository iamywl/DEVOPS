package com.devops.ticketing.inventory;

import java.util.List;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/**
 * Periodically lowers any Redis stock counter that is larger than PostgreSQL allows ({@code total - sold - live holds}).
 * This is the "self-heal" half of TS-054: after a Redis failover loses decrements, the counter is inflated until
 * this runs (or an inflated hold is rejected at confirm and clamps the counter itself). Clamp mode never raises
 * a counter; the separate raise step is gated (see ReservationService#raiseStockIfStable) and PostgreSQL's cap stays final. Off by default: {@code inventory.watchdog.enabled=true}.
 */
@Component
@ConditionalOnProperty(name = "inventory.watchdog.enabled", havingValue = "true")
public class StockWatchdog {
    private static final Logger log = LoggerFactory.getLogger(StockWatchdog.class);
    private final JdbcTemplate jdbc;
    private final ReservationService service;

    public StockWatchdog(JdbcTemplate jdbc, ReservationService service) {
        this.jdbc = jdbc;
        this.service = service;
    }

    /** A Redis master switch loses the writes acknowledged just before it: lower the inflated counters at once (and again after replicas settle). */
    @org.springframework.context.event.EventListener
    public void onMasterSwitch(SentinelSwitchGuard.RedisMasterSwitched e) {
        sweepCounters(false);
        java.util.concurrent.CompletableFuture.runAsync(() -> sweepCounters(false), java.util.concurrent.CompletableFuture.delayedExecutor(2, java.util.concurrent.TimeUnit.SECONDS));
    }

    @Scheduled(fixedDelayString = "${inventory.watchdog.interval-ms:30000}", initialDelayString = "${inventory.watchdog.interval-ms:30000}")
    public void run() {
        sweepCounters(true);
    }

    /**
     * @param repairLow also lift a counter that is BELOW what PostgreSQL still has (only on the periodic pass: it needs two
     *                  sightings an interval apart, which the 2s-spaced failover passes would not honour)
     */
    private void sweepCounters(boolean repairLow) {
        try {
            List<Map<String, Object>> items = jdbc.queryForList(
                    "SELECT event_id, sku FROM inventory_bucket GROUP BY event_id, sku HAVING sum(capacity) > 0 ORDER BY max(updated_at) DESC LIMIT 500");
            for (Map<String, Object> i : items) {
                service.rebuildStock((String) i.get("event_id"), (String) i.get("sku"), false);
                if (repairLow) service.raiseStockIfStable((String) i.get("event_id"), (String) i.get("sku"));
            }
        } catch (RuntimeException e) {
            log.warn("stock watchdog failed: {}", e.toString());
        }
    }
}
