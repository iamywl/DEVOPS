package com.devops.ticketing.inventory;

import io.lettuce.core.KillArgs;
import io.lettuce.core.RedisClient;
import io.lettuce.core.RedisURI;
import io.lettuce.core.sentinel.api.StatefulRedisSentinelConnection;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import jakarta.annotation.PostConstruct;
import jakarta.annotation.PreDestroy;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.data.redis.autoconfigure.DataRedisProperties;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.stereotype.Component;
import org.springframework.util.StringUtils;

/**
 * TS-101 follow-up: stop acknowledging writes on a superseded Redis master.
 *
 * <p>Lettuce resolves the master through Sentinel when a connection is opened and then keeps it. After a failover the
 * old master stays alive and {@code role:master} until Sentinel (or the kubelet) gets to it: measured 10.2 s in the
 * Testcontainers reproduction and ~11 s on prod (Sentinel switched at T0+1.7 s, the old pod terminated at ~T0+13 s).
 * Every reserve/confirm acknowledged in that window went to a node whose data is discarded when it rejoins as a
 * replica: 344 of 600 stock decrements and their holds vanished (counter 344, expected 0).
 *
 * <p>This guard polls Sentinel (100 ms, one cheap command). When the master address changed (seen twice in a row, so a
 * lagging Sentinel cannot flap us), it kills the normal client connections of the OLD master - the same
 * {@code CLIENT KILL TYPE normal} Sentinel itself issues once it demotes a node - so the pooled Lettuce connections
 * (and Redisson's) reconnect and re-resolve the master immediately. Replication links are not touched. Writes
 * acknowledged between the switch and the next poll can still be lost (async replication is the floor); the
 * {@link RedisMasterSwitched} event lets {@link StockWatchdog} lower the then-inflated counters right away.
 */
@Component
@ConditionalOnProperty(name = "spring.data.redis.sentinel.master")
public class SentinelSwitchGuard {
    private static final Logger log = LoggerFactory.getLogger(SentinelSwitchGuard.class);

    /** Published after the old master's clients were cut off. */
    public record RedisMasterSwitched(String oldMaster, String newMaster) {}

    private final DataRedisProperties props;
    private final ApplicationEventPublisher events;
    private final Counter switches;
    private final RedisClient client = RedisClient.create();
    private final ScheduledExecutorService poller = Executors.newSingleThreadScheduledExecutor(r -> {
        Thread t = new Thread(r, "sentinel-switch-guard");
        t.setDaemon(true);
        return t;
    });
    private StatefulRedisSentinelConnection<String, String> sentinel;
    private String current;     // master we believe is in charge
    private String candidate;   // a different address seen once

    public SentinelSwitchGuard(DataRedisProperties props, ApplicationEventPublisher events, MeterRegistry meters) {
        this.props = props;
        this.events = events;
        this.switches = meters.counter("inventory.redis.master_switch");
    }

    @PostConstruct
    void start() {
        poller.scheduleWithFixedDelay(this::tick, 100, 100, TimeUnit.MILLISECONDS);
    }

    @PreDestroy
    void stop() {
        poller.shutdownNow();
        close();
        client.shutdown();
    }

    void tick() {
        try {
            String master = lookup();
            if (master == null) return;
            if (current == null) {
                current = master;
            } else if (!master.equals(current)) {
                if (!master.equals(candidate)) {
                    candidate = master;      // wait for a second sighting
                } else {
                    String old = current;
                    current = master;
                    candidate = null;
                    onSwitch(old, master);
                }
            } else {
                candidate = null;
            }
        } catch (RuntimeException e) {
            log.debug("sentinel poll failed: {}", e.toString());
            close();
        }
    }

    private String lookup() {
        if (sentinel == null) sentinel = connect();
        if (sentinel == null) return null;
        Map<String, String> m = sentinel.sync().master(props.getSentinel().getMaster());
        String ip = m.get("ip");
        String port = m.get("port");
        return ip == null || port == null ? null : ip + ":" + port;
    }

    private StatefulRedisSentinelConnection<String, String> connect() {
        for (String node : props.getSentinel().getNodes()) {
            try {
                String[] hp = node.replaceFirst("^redis://", "").split(":");
                RedisURI uri = RedisURI.builder().withHost(hp[0]).withPort(Integer.parseInt(hp[1])).withTimeout(Duration.ofSeconds(1)).build();
                if (StringUtils.hasText(props.getSentinel().getPassword())) uri.setPassword(props.getSentinel().getPassword().toCharArray());
                return client.connectSentinel(uri);
            } catch (RuntimeException e) {
                log.debug("sentinel {} unreachable: {}", node, e.toString());
            }
        }
        return null;
    }

    private void close() {
        if (sentinel != null) {
            try {
                sentinel.close();
            } catch (RuntimeException ignore) { /* best effort */ }
            sentinel = null;
        }
    }

    private void onSwitch(String oldMaster, String newMaster) {
        switches.increment();
        log.warn("Redis master switched {} -> {}: cutting client connections to the old master so no write is acknowledged on it", oldMaster, newMaster);
        try {
            String[] hp = oldMaster.split(":");
            RedisURI uri = RedisURI.builder().withHost(hp[0]).withPort(Integer.parseInt(hp[1])).withTimeout(Duration.ofSeconds(1)).build();
            if (StringUtils.hasText(props.getPassword())) uri.setPassword(props.getPassword().toCharArray());
            try (var c = client.connect(uri)) {
                c.sync().clientKill(KillArgs.Builder.typeNormal().skipme(true));
            }
        } catch (RuntimeException e) {
            log.info("old master {} not reachable (already down): {}", oldMaster, e.toString());
        }
        events.publishEvent(new RedisMasterSwitched(oldMaster, newMaster));
    }

    List<String> sentinelNodes() {
        return props.getSentinel().getNodes();
    }
}
