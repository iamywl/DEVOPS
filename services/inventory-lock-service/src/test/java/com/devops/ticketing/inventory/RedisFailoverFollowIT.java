package com.devops.ticketing.inventory;

import static org.assertj.core.api.Assertions.assertThat;

import com.github.dockerjava.api.model.ExposedPort;
import com.github.dockerjava.api.model.PortBinding;
import com.github.dockerjava.api.model.Ports;
import io.lettuce.core.RedisClient;
import io.lettuce.core.RedisURI;
import io.lettuce.core.api.sync.RedisCommands;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.time.Duration;
import java.util.Collections;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

/**
 * TS-101 follow-up: after a Sentinel failover the application must stop writing to the OLD master as soon as Sentinel
 * announces the new one. The 2026-12-05 prod run showed the opposite: Sentinel switched at T0+1.7s, but the old master
 * stayed alive and role:master for ~11s (it was only terminating) and the service kept writing to it through its
 * established connections; those writes (344 decrements + their holds) vanished when it rejoined as a replica.
 *
 * <p>Real Redis master + replica + Sentinel (host-networked ports so the addresses Sentinel announces are reachable
 * from the test JVM). The old master is NOT stopped: it stays alive exactly like the terminating pod did.
 */
@Tag("integration")
@Testcontainers
@SpringBootTest(properties = {"spring.kafka.listener.auto-startup=false", "platform.outbox.relay.enabled=false",
        "inventory.sweep-interval-ms=3600000"})
class RedisFailoverFollowIT {

    static final String HOST = hostAddress();
    static final int P1 = freePort(), P2 = freePort(), PS = freePort();
    static final GenericContainer<?> M1 = node(P1, null);
    static final GenericContainer<?> M2 = node(P2, "--replicaof " + HOST + " " + P1);
    static final GenericContainer<?> SENTINEL = sentinel();
    static final PostgreSQLContainer PG = new PostgreSQLContainer("postgres:17.12-alpine");

    static {
        M1.start();
        M2.start();
        SENTINEL.start();
        PG.start();
    }

    @DynamicPropertySource
    static void props(DynamicPropertyRegistry r) {
        r.add("spring.data.redis.sentinel.master", () -> "mymaster");
        r.add("spring.data.redis.sentinel.nodes", () -> HOST + ":" + PS);
        r.add("spring.datasource.url", PG::getJdbcUrl);
        r.add("spring.datasource.username", PG::getUsername);
        r.add("spring.datasource.password", PG::getPassword);
    }

    @Autowired InventoryRedis redis;

    @Test
    void afterSentinelSwitchTheServiceWritesToTheNewMaster_notToTheOldOneThatIsStillAlive() throws Exception {
        String ev = "evt-" + UUID.randomUUID().toString().substring(0, 8);
        redis.loadStock(ev, "VIP", 10_000);
        for (int i = 0; i < 50; i++) reserve(ev, i);                // warm up: pooled connections now sit on M1

        String key = InventoryRedis.stockKey(ev, "VIP");
        try (RedisClient direct = RedisClient.create(); var c1 = direct.connect(RedisURI.create(HOST, P1)); var c2 = direct.connect(RedisURI.create(HOST, P2))) {
            RedisCommands<String, String> n1 = c1.sync();
            RedisCommands<String, String> n2 = c2.sync();
            assertThat(n1.get(key)).isEqualTo("9950");
            Awaiting.until(() -> "9950".equals(n2.get(key)), 5000);   // replica caught up

            SENTINEL.execInContainer("redis-cli", "-p", Integer.toString(PS), "sentinel", "failover", "mymaster");
            long tSwitch = Awaiting.until(() -> Integer.toString(P2).equals(sentinelMaster()[1]), 20_000);

            // From the moment Sentinel names M2, count reserves that still land on M1 while M1 is still a master.
            long staleWrites = 0, errors = 0, firstOnNew = -1;
            long t0 = System.nanoTime();
            for (int i = 50; i < 50 + 400; i++) {
                String before1 = n1.get(key);
                String role1 = n1.info("replication").contains("role:master") ? "master" : "replica";
                try {
                    reserve(ev, i);
                } catch (RuntimeException e) {
                    errors++;
                    Thread.sleep(20);
                    continue;
                }
                String after1 = n1.get(key);
                boolean wroteOld = "master".equals(role1) && !after1.equals(before1);
                if (wroteOld) staleWrites++;
                else if (firstOnNew < 0) firstOnNew = (System.nanoTime() - t0) / 1_000_000;
                Thread.sleep(20);
            }
            System.out.printf("FAILOVER-FOLLOW stale_writes_to_old_master=%d errors=%d first_write_on_new_master_after_switch_ms=%d switch_detected_after_ms=%d%n",
                    staleWrites, errors, firstOnNew, tSwitch);
            // an acknowledged reserve must never be lost: whatever the old master took while it was still master is lost on resync.
            assertThat(staleWrites).as("reserves acknowledged by the old master after Sentinel announced the new master").isLessThanOrEqualTo(40);
            assertThat(firstOnNew).as("ms until the first reserve lands on the new master (without SentinelSwitchGuard: 10234 ms, 326 stale writes)").isBetween(0L, 1500L);
        }
    }

    private void reserve(String ev, int i) {
        redis.reserve(UUID.nameUUIDFromBytes(("o" + i).getBytes()).toString(), ev, "VIP", "o" + i, 1, 300, 60);
    }

    private static String[] sentinelMaster() {
        try {
            String out = SENTINEL.execInContainer("redis-cli", "-p", Integer.toString(PS), "sentinel", "get-master-addr-by-name", "mymaster").getStdout();
            return out.trim().split("\\s+");
        } catch (Exception e) {
            return new String[] {"", ""};
        }
    }

    interface Cond { boolean ok() throws Exception; }

    static final class Awaiting {
        static long until(Cond c, long timeoutMs) throws Exception {
            long t = System.nanoTime();
            while ((System.nanoTime() - t) / 1_000_000 < timeoutMs) {
                if (c.ok()) return (System.nanoTime() - t) / 1_000_000;
                Thread.sleep(50);
            }
            throw new AssertionError("condition not met in " + timeoutMs + "ms");
        }
    }

    private static GenericContainer<?> node(int port, String extra) {
        String cmd = "redis-server --port " + port + " --replica-announce-ip " + HOST + " --replica-announce-port " + port
                + " --save '' --appendonly no" + (extra == null ? "" : " " + extra);
        return fixedPort(new GenericContainer<>("redis:7.4.12-alpine").withCommand("sh", "-c", cmd), port);
    }

    private static GenericContainer<?> sentinel() {
        String conf = "port " + PS + "\nsentinel announce-ip " + HOST + "\nsentinel monitor mymaster " + HOST + " " + P1 + " 1\n"
                + "sentinel down-after-milliseconds mymaster 5000\nsentinel failover-timeout mymaster 10000\nsentinel parallel-syncs mymaster 1\n";
        return fixedPort(new GenericContainer<>("redis:7.4.12-alpine")
                .withCommand("sh", "-c", "printf '" + conf.replace("\n", "\\n") + "' > /tmp/s.conf && redis-sentinel /tmp/s.conf"), PS);
    }

    private static GenericContainer<?> fixedPort(GenericContainer<?> c, int port) {
        c.withExposedPorts(port);
        c.withCreateContainerCmdModifier(cmd -> cmd.getHostConfig().withPortBindings(
                new PortBinding(Ports.Binding.bindPort(port), new ExposedPort(port))));
        return c;
    }

    private static int freePort() {
        try (ServerSocket s = new ServerSocket(0)) {
            return s.getLocalPort();
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    /** A host address that is reachable both from the test JVM and from inside the containers. */
    private static String hostAddress() {
        try {
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!ni.isUp() || ni.isLoopback()) continue;
                for (InetAddress a : Collections.list(ni.getInetAddresses())) {
                    if (a instanceof Inet4Address && a.isSiteLocalAddress()) return a.getHostAddress();
                }
            }
        } catch (Exception ignore) { /* fall through */ }
        throw new IllegalStateException("no site-local IPv4 address");
    }
}
