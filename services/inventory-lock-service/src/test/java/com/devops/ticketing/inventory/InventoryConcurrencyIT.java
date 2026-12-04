package com.devops.ticketing.inventory;

import static org.assertj.core.api.Assertions.assertThat;

import com.devops.ticketing.common.event.EventEnvelope;
import com.devops.ticketing.common.web.ApiException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

/**
 * Zero-oversell proof against real Redis + PostgreSQL. Needs Docker: ./gradlew :inventory-lock-service:integrationTest
 */
@Tag("integration")
@Testcontainers
@SpringBootTest(properties = {
        "spring.kafka.listener.auto-startup=false",
        "platform.outbox.relay.enabled=false",
        "inventory.reservation-ttl=3s",
        "inventory.hash-grace=5s",
        "inventory.sweep-interval-ms=200"})
class InventoryConcurrencyIT {

    @Container
    static final GenericContainer<?> REDIS = new GenericContainer<>("redis:7.4.12-alpine").withExposedPorts(6379);
    @Container
    static final PostgreSQLContainer PG = new PostgreSQLContainer("postgres:17.12-alpine");

    @DynamicPropertySource
    static void props(DynamicPropertyRegistry r) {
        r.add("spring.data.redis.host", REDIS::getHost);
        r.add("spring.data.redis.port", () -> REDIS.getMappedPort(6379));
        r.add("spring.datasource.url", PG::getJdbcUrl);
        r.add("spring.datasource.username", PG::getUsername);
        r.add("spring.datasource.password", PG::getPassword);
    }

    @Autowired ReservationService service;
    @Autowired InventoryRedis redis;
    @Autowired JdbcTemplate jdbc;
    @Autowired PaymentFailedConsumer compensation;

    private static String ev() { return "evt-" + UUID.randomUUID().toString().substring(0, 8); }

    @Test
    void hundredThreadsAgainstStock40_exactly40Succeed_oversellZero() throws Exception {
        String event = ev();
        redis.loadStock(event, "VIP", 40);
        int threads = 100;
        AtomicInteger ok = new AtomicInteger();
        AtomicInteger soldOut = new AtomicInteger();
        List<String> reservationIds = java.util.Collections.synchronizedList(new ArrayList<>());
        runConcurrently(threads, i -> {
            try {
                var r = service.reserve(event, "VIP", 1, "order-" + event + "-" + i);
                ok.incrementAndGet();
                reservationIds.add(r.reservationId());
            } catch (ApiException e) {
                assertThat(e.code()).isEqualTo("INSUFFICIENT_STOCK");
                soldOut.incrementAndGet();
            }
        });
        assertThat(ok.get()).as("successful reservations").isEqualTo(40);
        assertThat(soldOut.get()).isEqualTo(60);
        assertThat(redis.availableStock(event, "VIP")).as("remaining stock, never negative").isEqualTo(0L);
        assertThat(reservationIds).doesNotHaveDuplicates();

        // confirm all winners concurrently: PG sold == 40, redis stock still 0 => oversell = 0
        runConcurrently(reservationIds.size(), i -> service.confirm(reservationIds.get(i)));
        Long sold = jdbc.queryForObject("SELECT sold_quantity FROM inventory_item WHERE event_id = ? AND sku = 'VIP'", Long.class, event);
        assertThat(sold).isEqualTo(40L);
        Integer confirmedRows = jdbc.queryForObject("SELECT count(*) FROM reservation WHERE event_id = ? AND status = 'CONFIRMED'", Integer.class, event);
        assertThat(confirmedRows).isEqualTo(40);
    }

    @Test
    void sameOrderReservedTwiceHoldsStockOnce() {
        String event = ev();
        redis.loadStock(event, "R", 5);
        var a = service.reserve(event, "R", 2, "order-same");
        var b = service.reserve(event, "R", 2, "order-same");
        assertThat(b.reservationId()).isEqualTo(a.reservationId());
        assertThat(b.replay()).isTrue();
        assertThat(redis.availableStock(event, "R")).isEqualTo(3L);
    }

    @Test
    void confirmRacingReleaseHasExactlyOneWinnerAndStockStaysConsistent() throws Exception {
        String event = ev();
        int total = 30;
        redis.loadStock(event, "S", total);
        List<String> ids = new ArrayList<>();
        for (int i = 0; i < total; i++) ids.add(service.reserve(event, "S", 1, "o-" + event + "-" + i).reservationId());
        assertThat(redis.availableStock(event, "S")).isEqualTo(0L);

        AtomicInteger confirmed = new AtomicInteger();
        AtomicInteger released = new AtomicInteger();
        runConcurrently(total * 2, i -> {
            String id = ids.get(i % total);
            if (i < total) {
                try {
                    service.confirm(id);
                    confirmed.incrementAndGet();
                } catch (ApiException e) { /* lost the race to release */ }
            } else if (service.release(id) == ReservationService.ReleaseOutcome.RESTORED) {
                released.incrementAndGet();
            }
        });
        long stock = redis.availableStock(event, "S");
        Long sold = jdbc.queryForObject("SELECT COALESCE(SUM(sold_quantity),0) FROM inventory_item WHERE event_id = ?", Long.class, event);
        assertThat(sold).isEqualTo((long) confirmed.get());
        assertThat(stock).isEqualTo(released.get());
        assertThat(stock + sold).as("restored + sold == initial: no leak, no double restore").isEqualTo(total);
    }

    @Test
    void expiredReservationsAreReclaimedExactlyOnce() throws Exception {
        String event = ev();
        redis.loadStock(event, "GA", 10);
        for (int i = 0; i < 10; i++) service.reserve(event, "GA", 1, "exp-" + event + "-" + i);
        assertThat(redis.availableStock(event, "GA")).isEqualTo(0L);
        long deadline = System.currentTimeMillis() + 10_000;
        while (System.currentTimeMillis() < deadline && redis.availableStock(event, "GA") < 10) Thread.sleep(200);
        Thread.sleep(1000); // extra sweeps must not restore twice
        assertThat(redis.availableStock(event, "GA")).isEqualTo(10L);
    }

    @Test
    void duplicatePaymentFailedEventReleasesOnceAndEmitsOneInventoryReleased() throws Exception {
        String event = ev();
        redis.loadStock(event, "VIP", 3);
        var r = service.reserve(event, "VIP", 2, "order-comp-" + event);
        assertThat(redis.availableStock(event, "VIP")).isEqualTo(1L);

        String json = EventEnvelope.of("PaymentFailed", "order-comp-" + event, null,
                Map.of("orderId", "order-comp-" + event, "reservationId", r.reservationId(), "reason", "CARD_DECLINED")).toJson();
        runConcurrently(8, i -> compensation.handle(json)); // redelivery storm of the SAME eventId
        assertThat(redis.availableStock(event, "VIP")).as("stock restored once").isEqualTo(3L);
        Integer events = jdbc.queryForObject("SELECT count(*) FROM outbox WHERE topic = 'inventory.released' AND aggregate_id = ?", Integer.class, "order-comp-" + event);
        assertThat(events).isEqualTo(1);
    }

    private interface Task { void run(int i) throws Exception; }

    private static void runConcurrently(int n, Task task) throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(n);
        CountDownLatch go = new CountDownLatch(1);
        List<Future<?>> fs = new ArrayList<>();
        for (int i = 0; i < n; i++) {
            final int idx = i;
            fs.add(pool.submit(() -> {
                go.await();
                task.run(idx);
                return null;
            }));
        }
        go.countDown();
        for (Future<?> f : fs) f.get();
        pool.shutdown();
    }
}
