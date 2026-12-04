package com.devops.ticketing.queue;

import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/**
 * Admission controller: every tick admits {@code queue.admission-rate} users/sec per active event
 * (moves them from the ZSET to the admitted SET). Safe to run on every replica: the Lua script lets
 * exactly one instance win each tick.
 */
@Component
public class AdmissionScheduler {
    private static final Logger log = LoggerFactory.getLogger(AdmissionScheduler.class);

    private final QueueRepository repo;
    private final QueueProperties props;
    private final MeterRegistry meters;
    private final Counter admittedCounter;
    private final Map<String, AtomicLong> lengths = new ConcurrentHashMap<>();

    public AdmissionScheduler(QueueRepository repo, QueueProperties props, MeterRegistry meters) {
        this.repo = repo;
        this.props = props;
        this.meters = meters;
        this.admittedCounter = meters.counter("queue.admitted");
    }

    @Scheduled(fixedDelayString = "${queue.admission-interval-ms:1000}", initialDelayString = "${queue.admission-interval-ms:1000}")
    public void tick() {
        try {
            for (String eventId : repo.activeEvents()) {
                long n = repo.admit(eventId, props.admitPerTick(), props.admissionIntervalMs(), 6 * 3600L);
                if (n > 0) {
                    admittedCounter.increment(n);
                    log.debug("admitted {} for event {}", n, eventId);
                }
                lengths.computeIfAbsent(eventId, id -> {
                    AtomicLong g = new AtomicLong();
                    meters.gauge("queue.length", io.micrometer.core.instrument.Tags.of("event", id), g);
                    return g;
                }).set(repo.length(eventId));
            }
        } catch (RuntimeException e) {
            log.warn("admission tick failed: {}", e.toString());
        }
    }
}
