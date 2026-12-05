package com.devops.ticketing.inventory;

import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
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
    private final Counter settled;
    private final JdbcTemplate jdbc;

    public ExpirySweeper(InventoryRedis redis, InventoryProperties props, MeterRegistry meters, JdbcTemplate jdbc) {
        this.jdbc = jdbc;
        this.settled = meters.counter("inventory.expired.settled_confirmed");
        this.redis = redis;
        this.props = props;
        this.restored = meters.counter("inventory.expired.restored");
    }

    @Scheduled(fixedDelayString = "${inventory.sweep-interval-ms:1000}")
    public void sweep() {
        try {
            List<String> due;
            do {
                due = redis.dueHolds(props.sweepBatch());
                if (due.isEmpty()) break;
                // One snapshot drives both steps: only holds PostgreSQL was asked about can be restored. A hold that becomes
                // visible after the snapshot (failover replay, deadline passing) waits for the next tick instead of being
                // restored blind - that gap was the flaky "expected 4 but was 5" and a real +1 on the counter.
                java.util.Set<String> sold = settleSoldHolds(due);
                List<String> toRestore = due.stream().filter(m -> !sold.contains(idOf(m))).toList();
                List<String> ids = redis.sweep(toRestore);
                if (!ids.isEmpty()) {
                    restored.increment(ids.size());
                    log.info("restored stock of {} expired reservation(s)", ids.size());
                }
            } while (due.size() >= props.sweepBatch());
        } catch (RuntimeException e) {
            // includes a failed PostgreSQL lookup: skipping the tick is safe, restoring without the check is not
            log.warn("sweep failed (retried next tick): {}", e.toString());
        }
    }

    private static String idOf(String member) {
        int bar = member.indexOf('|');
        return bar > 0 ? member.substring(0, bar) : member;
    }

    /**
     * I3 (stock conservation) +2/+4 after a Redis failover: a confirm whose Lua transition was lost in the failover
     * leaves the hold RESERVED on the new master although PostgreSQL already sold the seat. When its deadline passes
     * the sweeper would give that seat back a second time (counter too high). Before reclaiming, ask PostgreSQL: a hold
     * whose reservation is CONFIRMED there is settled as CONFIRMED instead of restored. Normal abandoned holds have no
     * PG row and fall through to the sweep.
     *
     * @return ids of the due holds that PostgreSQL has as CONFIRMED (settled now or already gone) - never to be restored
     */
    private java.util.Set<String> settleSoldHolds(List<String> due) {
        java.util.Map<String, String> memberById = new java.util.HashMap<>();
        for (String m : due) memberById.put(idOf(m), m);
        List<String> confirmed = jdbc.query("SELECT id::text FROM reservation WHERE id = ANY (?::uuid[]) AND status = 'CONFIRMED'",
                ps -> ps.setArray(1, ps.getConnection().createArrayOf("text", memberById.keySet().toArray())),
                (rs, i) -> rs.getString(1));
        for (String id : confirmed) {
            if (redis.settleConfirmed(memberById.get(id), props.confirmedRetention().toSeconds())) {
                settled.increment();
                log.warn("hold {} was already sold in PostgreSQL (confirm transition lost in a Redis failover): settled as CONFIRMED, seat not restored", id);
            }
        }
        return new java.util.HashSet<>(confirmed);
    }
}
