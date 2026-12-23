package com.devops.ticketing.inventory;

import static org.assertj.core.api.Assertions.assertThat;

import com.devops.ticketing.common.event.EventEnvelope;
import com.devops.ticketing.common.web.ApiException;
import java.math.BigDecimal;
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
    @Autowired org.springframework.data.redis.core.StringRedisTemplate rawRedis;
    @Autowired org.springframework.transaction.support.TransactionTemplate txTemplate;
    @Autowired StockBuckets stockBuckets;
    @Autowired ExpirySweeper sweeper;

    private static String ev() { return "evt-" + UUID.randomUUID().toString().substring(0, 8); }

    @Test
    void hundredThreadsAgainstStock40_exactly40Succeed_oversellZero() throws Exception {
        String event = ev();
        service.loadStock(event, "VIP", 40);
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

    /** known-limitations 12 */
    @Test
    void amountMustBeUnitPriceTimesQuantity_andARefusalTakesNoHold() {
        String event = ev();
        service.loadStock(event, "VIP", 5);
        assertRefused("PRICE_NOT_SET", event, 1, "220000.00", "KRW");
        service.loadStock(event, "VIP", 5, new BigDecimal("220000.00"));
        assertRefused("PRICE_MISMATCH", event, 1, "0.01", "KRW");
        assertRefused("PRICE_MISMATCH", event, 2, "220000.00", "KRW");
        assertRefused("PRICE_MISMATCH", event, 1, "220000.00", "VND");
        assertThat(redis.availableStock(event, "VIP")).isEqualTo(5L);

        service.reserve(event, "VIP", 2, "o-" + event, new BigDecimal("440000"), "KRW");
        assertThat(redis.availableStock(event, "VIP")).isEqualTo(3L);
        // same order again with another amount: the existing hold must not let it through
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.reserve(event, "VIP", 2, "o-" + event, BigDecimal.ONE, "KRW"))
                .isInstanceOf(ApiException.class);

        service.loadStock(event, "VIP", 5); // no price given: the earlier one stays
        service.reserve(event, "VIP", 1, "o2-" + event, new BigDecimal("220000.00"), "KRW");
        service.loadStock(event, "VIP", 5, new BigDecimal("1000")); // a new price applies at once on this pod
        assertRefused("PRICE_MISMATCH", event, 1, "220000.00", "KRW");
    }

    private void assertRefused(String code, String event, int qty, String amount, String currency) {
        org.assertj.core.api.Assertions.assertThatThrownBy(
                        () -> service.reserve(event, "VIP", qty, "refused-" + event, new BigDecimal(amount), currency))
                .isInstanceOfSatisfying(ApiException.class, e -> assertThat(e.code()).isEqualTo(code));
    }

    @Test
    void sameOrderReservedTwiceHoldsStockOnce() {
        String event = ev();
        service.loadStock(event, "R", 5);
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
        service.loadStock(event, "S", total);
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
        service.loadStock(event, "GA", 10);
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
        service.loadStock(event, "VIP", 3);
        var r = service.reserve(event, "VIP", 2, "order-comp-" + event);
        assertThat(redis.availableStock(event, "VIP")).isEqualTo(1L);

        String json = EventEnvelope.of("PaymentFailed", "order-comp-" + event, null,
                Map.of("orderId", "order-comp-" + event, "reservationId", r.reservationId(), "reason", "CARD_DECLINED")).toJson();
        runConcurrently(8, i -> compensation.handle(json)); // redelivery storm of the SAME eventId
        assertThat(redis.availableStock(event, "VIP")).as("stock restored once").isEqualTo(3L);
        Integer events = jdbc.queryForObject("SELECT count(*) FROM outbox WHERE topic = 'inventory.released' AND aggregate_id = ?", Integer.class, "order-comp-" + event);
        assertThat(events).isEqualTo(1);
    }

    // ---- TS-054: PostgreSQL is the authority; an inflated Redis counter can never oversell ---------------------

    @Test
    void inflatedRedisCounterAfterFailover_pgCapStopsOversell_andRejectedHoldsAreNotRestored() throws Exception {
        inflatedCounterScenario();
    }

    /** TS-112: the same contended scenario 40 times in a row; a lock-order bug shows up as a deadlock in some iteration. */
    @org.junit.jupiter.api.RepeatedTest(40)
    void inflatedRedisCounterScenario_repeated_neverDeadlocks() throws Exception {
        long before = jdbc.queryForObject("SELECT deadlocks FROM pg_stat_database WHERE datname = current_database()", Long.class);
        inflatedCounterScenario();
        // the confirm retry must not be what saves us: PostgreSQL itself must not have detected any deadlock
        assertThat(jdbc.queryForObject("SELECT deadlocks FROM pg_stat_database WHERE datname = current_database()", Long.class))
                .as("deadlocks detected by PostgreSQL during the scenario").isEqualTo(before);
    }

    private void inflatedCounterScenario() throws Exception {
        String event = ev();
        service.loadStock(event, "VIP", 10);
        // a failover loses decrements: Redis claims 30 seats while PostgreSQL knows there are 10
        redis.loadStock(event, "VIP", 30);
        int threads = 30;
        AtomicInteger confirmed = new AtomicInteger();
        AtomicInteger rejected = new AtomicInteger();
        runConcurrently(threads, i -> {
            var r = service.reserve(event, "VIP", 1, "o-" + event + "-" + i); // Redis lets all 30 hold a seat
            try {
                service.confirm(r.reservationId());
                confirmed.incrementAndGet();
            } catch (ApiException e) {
                assertThat(e.code()).isEqualTo("CAPACITY_EXCEEDED");
                rejected.incrementAndGet();
            }
        });
        assertThat(confirmed.get()).as("only the authoritative 10 seats can be sold").isEqualTo(10);
        assertThat(rejected.get()).isEqualTo(20);
        assertThat(jdbc.queryForObject("SELECT sold_quantity FROM inventory_item WHERE event_id = ?", Long.class, event)).isEqualTo(10L);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM reservation WHERE event_id = ? AND status = 'CONFIRMED'", Integer.class, event)).isEqualTo(10);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM reservation WHERE event_id = ?", Integer.class, event))
                .as("rejected holds leave no PG row").isEqualTo(10);
        assertThat(redis.availableStock(event, "VIP")).as("counter clamped to total - sold - live = 0, never raised by rejections").isEqualTo(0L);
    }

    @Test
    void dbConstraintIsTheLastDefence_soldCannotExceedTotalEvenWithDirectSql() {
        String event = ev();
        service.loadStock(event, "VIP", 3);
        org.assertj.core.api.Assertions.assertThatThrownBy(() ->
                jdbc.update("UPDATE inventory_item SET sold_quantity = 4 WHERE event_id = ?", event))
                .isInstanceOf(org.springframework.dao.DataIntegrityViolationException.class);
    }

    @Test
    void confirmWithoutAuthoritativeRowIsRefused() {
        String event = ev();
        redis.loadStock(event, "NOROW", 5); // Redis only, PG never told how many seats exist
        var r = service.reserve(event, "NOROW", 1, "o-norow-" + event);
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.confirm(r.reservationId()))
                .isInstanceOfSatisfying(ApiException.class, e -> assertThat(e.code()).isEqualTo("CAPACITY_EXCEEDED"));
    }

    @Test
    void rebuildRestoresCounterFromTotalMinusSoldMinusLiveHolds() {
        String event = ev();
        service.loadStock(event, "GA", 20);
        var a = service.reserve(event, "GA", 3, "o-a-" + event);
        service.confirm(a.reservationId());                          // sold 3
        service.reserve(event, "GA", 2, "o-b-" + event);              // live hold 2
        assertThat(redis.availableStock(event, "GA")).isEqualTo(15L);

        redis.loadStock(event, "GA", 20);                             // failover: counter reverted to a stale value
        var clamped = service.rebuildStock(event, "GA", false);
        assertThat(clamped.target()).isEqualTo(15L);
        assertThat(clamped.live()).isEqualTo(2L);
        assertThat(redis.availableStock(event, "GA")).as("clamp lowers an inflated counter").isEqualTo(15L);

        redis.loadStock(event, "GA", 1);                              // counter too low: clamp must never raise
        assertThat(service.rebuildStock(event, "GA", false).target()).isEqualTo(15L);
        assertThat(redis.availableStock(event, "GA")).isEqualTo(1L);
        service.rebuildStock(event, "GA", true);                      // force sets it exactly
        assertThat(redis.availableStock(event, "GA")).isEqualTo(15L);
    }

    // ---- TS-053: a refunded order's confirmed seat is given back --------------------------------------------

    @Test
    void releaseOfAConfirmedReservationCancelsTheSale_pgAndRedis_exactlyOnce() throws Exception {
        String event = ev();
        service.loadStock(event, "VIP", 5);
        var r = service.reserve(event, "VIP", 2, "o-cancel-" + event);
        service.confirm(r.reservationId());
        assertThat(redis.availableStock(event, "VIP")).isEqualTo(3L);
        assertThat(jdbc.queryForObject("SELECT sold_quantity FROM inventory_item WHERE event_id = ?", Long.class, event)).isEqualTo(2L);

        List<ReservationService.ReleaseOutcome> outcomes = java.util.Collections.synchronizedList(new ArrayList<>());
        runConcurrently(6, i -> outcomes.add(service.compensate(r.reservationId())));
        assertThat(outcomes.stream().filter(o -> o == ReservationService.ReleaseOutcome.CONFIRMATION_CANCELLED)).as("one winner").hasSize(1);
        assertThat(outcomes.stream().filter(o -> o == ReservationService.ReleaseOutcome.NOOP)).hasSize(5);
        assertThat(redis.availableStock(event, "VIP")).as("seats back, once").isEqualTo(5L);
        assertThat(jdbc.queryForObject("SELECT sold_quantity FROM inventory_item WHERE event_id = ?", Long.class, event)).isZero();
        assertThat(jdbc.queryForObject("SELECT status FROM reservation WHERE id = ?::uuid", String.class, r.reservationId())).isEqualTo("CANCELLED");
        assertThat(service.status(r.reservationId())).isEqualTo("CANCELLED");
        // and a late confirm of the cancelled hold must fail, never resurrect the sale
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.confirm(r.reservationId())).isInstanceOf(ApiException.class);
    }

    @Test
    void explicitReleaseNeverUndoesAConfirmedSale() {
        String event = ev();
        service.loadStock(event, "VIP", 3);
        var r = service.reserve(event, "VIP", 1, "o-rel-" + event);
        service.confirm(r.reservationId());
        assertThat(service.release(r.reservationId())).isEqualTo(ReservationService.ReleaseOutcome.NOOP);
        assertThat(service.status(r.reservationId())).isEqualTo("CONFIRMED");
        assertThat(jdbc.queryForObject("SELECT sold_quantity FROM inventory_item WHERE event_id = ?", Long.class, event)).isEqualTo(1L);
    }

    @Test
    void paymentFailedForAnAlreadyConfirmedReservationRestoresTheSeat() throws Exception {
        String event = ev();
        service.loadStock(event, "VIP", 4);
        var r = service.reserve(event, "VIP", 1, "order-late-" + event);
        service.confirm(r.reservationId()); // confirm succeeded at inventory, the response was lost, order refunded
        String json = EventEnvelope.of("PaymentFailed", "order-late-" + event, null,
                Map.of("orderId", "order-late-" + event, "reservationId", r.reservationId(), "reason", "INVENTORY_CONFIRM_FAILED")).toJson();
        runConcurrently(5, i -> compensation.handle(json));
        assertThat(redis.availableStock(event, "VIP")).isEqualTo(4L);
        assertThat(jdbc.queryForObject("SELECT sold_quantity FROM inventory_item WHERE event_id = ?", Long.class, event)).isZero();
        String payload = jdbc.queryForObject("SELECT payload FROM outbox WHERE topic = 'inventory.released' AND aggregate_id = ?", String.class, "order-late-" + event);
        assertThat(payload).contains("CONFIRMATION_CANCELLED");
    }

    @Test
    void statusReportsConfirmedSoTheOrderServiceCanSkipTheRefund() {
        String event = ev();
        service.loadStock(event, "VIP", 2);
        var r = service.reserve(event, "VIP", 1, "o-status-" + event);
        assertThat(service.status(r.reservationId())).isEqualTo("RESERVED");
        service.confirm(r.reservationId());
        assertThat(service.status(r.reservationId())).isEqualTo("CONFIRMED");
        assertThat(service.status(UUID.randomUUID().toString())).isNull();
    }

    // ---- TS-110: stock buckets (no single hot row) -----------------------------------------------------------

    private List<Map<String, Object>> bucketRows(String event, String sku) {
        return jdbc.queryForList("SELECT bucket_no, capacity, sold FROM inventory_bucket WHERE event_id = ? AND sku = ? ORDER BY bucket_no", event, sku);
    }

    @Test
    void bucketsSplitTheTotalExactly_sumOfCapacityEqualsTotal() {
        String event = ev();
        service.loadStock(event, "B", 37);
        var rows = bucketRows(event, "B");
        assertThat(rows).hasSize(16);
        assertThat(rows.stream().mapToLong(r -> ((Number) r.get("capacity")).longValue()).sum()).isEqualTo(37L);
        service.loadStock(event, "SMALL", 3);
        assertThat(bucketRows(event, "SMALL")).as("never more buckets than seats").hasSize(3);
        service.loadStock(event, "ZERO", 0);
        assertThat(bucketRows(event, "ZERO")).hasSize(1);
        assertThat(jdbc.queryForObject("SELECT total_quantity FROM inventory_item WHERE event_id = ? AND sku = 'B'", Long.class, event)).isEqualTo(37L);
    }

    @Test
    void manyThreadsConfirmConcurrently_sumSoldEqualsTotalExactly_andLoadIsSpreadOverBuckets() throws Exception {
        String event = ev();
        int total = 800;
        service.loadStock(event, "V", total);
        List<String> ids = java.util.Collections.synchronizedList(new ArrayList<>());
        runConcurrently(total, i -> ids.add(service.reserve(event, "V", 1, "o-" + event + "-" + i).reservationId()));
        assertThat(ids).hasSize(total);
        runConcurrently(total, i -> service.confirm(ids.get(i)));
        var rows = bucketRows(event, "V");
        assertThat(rows.stream().mapToLong(r -> ((Number) r.get("sold")).longValue()).sum()).as("sum(sold) == total").isEqualTo(total);
        for (var r : rows) assertThat(((Number) r.get("sold")).longValue()).isEqualTo(((Number) r.get("capacity")).longValue());
        assertThat(jdbc.queryForObject("SELECT count(*) FROM reservation_allocation WHERE reservation_id IN (SELECT id FROM reservation WHERE event_id = ?)", Integer.class, event)).isEqualTo(total);
    }

    @Test
    void whenSomeBucketsAreFullTheConfirmSpillsToOthers_andOverflowIsRefused() throws Exception {
        String event = ev();
        service.loadStock(event, "SP", 20);           // 16 buckets: 4 of capacity 2, 12 of capacity 1
        redis.loadStock(event, "SP", 30);              // inflated counter: 30 holds possible, only 20 seats exist
        AtomicInteger ok = new AtomicInteger();
        AtomicInteger refused = new AtomicInteger();
        runConcurrently(30, i -> {
            var r = service.reserve(event, "SP", 1, "o-" + event + "-" + i);
            try {
                service.confirm(r.reservationId());
                ok.incrementAndGet();
            } catch (ApiException e) {
                assertThat(e.code()).isEqualTo("CAPACITY_EXCEEDED");
                refused.incrementAndGet();
            }
        });
        assertThat(ok.get()).isEqualTo(20);
        assertThat(refused.get()).isEqualTo(10);
        for (var r : bucketRows(event, "SP")) assertThat(((Number) r.get("sold")).longValue()).isEqualTo(((Number) r.get("capacity")).longValue());
    }

    @Test
    void quantityLargerThanAnyBucketIsSplitAcrossBuckets_andCancelGivesBackToTheSameBuckets() {
        String event = ev();
        service.loadStock(event, "Q", 4);              // 4 buckets of capacity 1
        var big = service.reserve(event, "Q", 3, "o-big-" + event);
        service.confirm(big.reservationId());
        assertThat(jdbc.queryForObject("SELECT count(*) FROM reservation_allocation WHERE reservation_id = ?::uuid", Integer.class, big.reservationId())).isEqualTo(3);
        assertThat(bucketRows(event, "Q").stream().mapToLong(r -> ((Number) r.get("sold")).longValue()).sum()).isEqualTo(3L);
        var one = service.reserve(event, "Q", 1, "o-one-" + event);
        service.confirm(one.reservationId());
        assertThat(jdbc.queryForObject("SELECT sold_quantity FROM inventory_item WHERE event_id = ?", Long.class, event)).isEqualTo(4L);

        List<Integer> bigBuckets = jdbc.queryForList("SELECT bucket_no FROM reservation_allocation WHERE reservation_id = ?::uuid", Integer.class, big.reservationId());
        assertThat(service.compensate(big.reservationId())).isEqualTo(ReservationService.ReleaseOutcome.CONFIRMATION_CANCELLED);
        for (var r : bucketRows(event, "Q")) {
            int no = ((Number) r.get("bucket_no")).intValue();
            long sold = ((Number) r.get("sold")).longValue();
            if (bigBuckets.contains(no)) assertThat(sold).as("bucket %d given back", no).isZero();
        }
        assertThat(jdbc.queryForObject("SELECT sold_quantity FROM inventory_item WHERE event_id = ?", Long.class, event)).as("the other reservation's seat stays sold").isEqualTo(1L);
        assertThat(redis.availableStock(event, "Q")).isEqualTo(3L);
    }

    @Test
    void cancelRestoresTheBucketTheReservationUsed() {
        String event = ev();
        service.loadStock(event, "C", 16);
        var a = service.reserve(event, "C", 1, "o-a-" + event);
        var b = service.reserve(event, "C", 1, "o-b-" + event);
        service.confirm(a.reservationId());
        service.confirm(b.reservationId());
        int bucketOfA = jdbc.queryForObject("SELECT bucket_no FROM reservation_allocation WHERE reservation_id = ?::uuid", Integer.class, a.reservationId());
        int bucketOfB = jdbc.queryForObject("SELECT bucket_no FROM reservation_allocation WHERE reservation_id = ?::uuid", Integer.class, b.reservationId());
        service.compensate(a.reservationId());
        for (var r : bucketRows(event, "C")) {
            int no = ((Number) r.get("bucket_no")).intValue();
            long expected = (no == bucketOfB && no != bucketOfA) ? 1L : (no == bucketOfA && no == bucketOfB) ? 1L : 0L;
            assertThat(((Number) r.get("sold")).longValue()).as("bucket %d", no).isEqualTo(expected);
        }
    }

    @Test
    void oldPodsUpdateOfTheCompatibilityViewIsRoutedToBucketsAndStillCapped() {
        String event = ev();
        service.loadStock(event, "OLD", 5);
        // exactly what a 0.2.0 pod runs during a rolling deploy
        String sql = "UPDATE inventory_item SET sold_quantity = sold_quantity + ?, updated_at = now() WHERE event_id = ? AND sku = ? AND sold_quantity + ? <= total_quantity";
        assertThat(jdbc.update(sql, 3, event, "OLD", 3)).isEqualTo(1);
        assertThat(jdbc.update(sql, 3, event, "OLD", 3)).as("guarded by the WHERE").isZero();
        assertThat(jdbc.queryForObject("SELECT sold_quantity FROM inventory_item WHERE event_id = ? AND sku = 'OLD'", Long.class, event)).isEqualTo(3L);
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> jdbc.update("UPDATE inventory_item SET sold_quantity = 9 WHERE event_id = ? AND sku = 'OLD'", event))
                .isInstanceOf(org.springframework.dao.DataIntegrityViolationException.class);
        assertThat(jdbc.update("UPDATE inventory_item SET sold_quantity = sold_quantity - 2 WHERE event_id = ? AND sku = 'OLD'", event)).isEqualTo(1);
        assertThat(jdbc.queryForObject("SELECT sold_quantity FROM inventory_item WHERE event_id = ? AND sku = 'OLD'", Long.class, event)).isEqualTo(1L);
    }

    /** Reference numbers only (local Testcontainers, no synchronous replication): single hot row vs buckets with the lock held 5 ms per commit. */
    @Test
    void bucketsBeatTheSingleHotRowWhenTheCommitIsSlow_referenceNumbers() throws Exception {
        String event = ev();
        int ops = 400;
        jdbc.update("CREATE TABLE IF NOT EXISTS hot_single(event_id text primary key, total bigint, sold bigint)");
        jdbc.update("INSERT INTO hot_single VALUES (?, ?, 0)", event, ops);
        service.loadStock(event, "T", ops);
        long t0 = System.nanoTime();
        runConcurrently(20, w -> {
            for (int i = 0; i < ops / 20; i++) txTemplate.executeWithoutResult(st -> {
                assertThat(jdbc.update("UPDATE hot_single SET sold = sold + 1 WHERE event_id = ? AND sold + 1 <= total", event)).isEqualTo(1);
                jdbc.execute("SELECT pg_sleep(0.005)");   // stands in for the synchronous-replication commit wait
            });
        });
        long singleMs = (System.nanoTime() - t0) / 1_000_000;
        long t1 = System.nanoTime();
        runConcurrently(20, w -> {
            for (int i = 0; i < ops / 20; i++) txTemplate.executeWithoutResult(st -> {
                assertThat(stockBuckets.allocate(event, "T", 1)).hasSize(1);
                jdbc.execute("SELECT pg_sleep(0.005)");
            });
        });
        long bucketMs = (System.nanoTime() - t1) / 1_000_000;
        System.out.printf("TS-110 reference: %d single-row updates %d ms, %d bucket allocations %d ms (20 threads, 5 ms lock hold)%n", ops, singleMs, ops, bucketMs);
        assertThat(bucketRows(event, "T").stream().mapToLong(r -> ((Number) r.get("sold")).longValue()).sum()).isEqualTo(ops);
        assertThat(bucketMs).as("buckets must be faster than one serialised row").isLessThan(singleMs);
    }

    // ---- TS-110: refusal reasons are distinguishable ---------------------------------------------------------

    /** TS-139: confirmed hashes live for minutes, not a day; PostgreSQL must answer for a sale whose hash is gone. */
    @Test
    void afterTheConfirmedHashExpires_confirmReplaysAndCompensationStillGivesTheSeatBackOnce() {
        String event = ev();
        service.loadStock(event, "EXP", 5);
        var r = service.reserve(event, "EXP", 1, "o-exp-" + event);
        service.confirm(r.reservationId());
        assertThat(rawRedis.getExpire("resv:" + r.reservationId())).as("confirmed hash TTL, seconds").isBetween(1L, 600L);
        rawRedis.delete("resv:" + r.reservationId());

        service.confirm(r.reservationId());
        assertThat(service.status(r.reservationId())).isEqualTo("CONFIRMED");
        assertThat(redis.availableStock(event, "EXP")).isEqualTo(4L);
        assertThat(service.compensate(r.reservationId())).isEqualTo(ReservationService.ReleaseOutcome.CONFIRMATION_CANCELLED);
        assertThat(service.compensate(r.reservationId())).isNotEqualTo(ReservationService.ReleaseOutcome.CONFIRMATION_CANCELLED);
        assertThat(redis.availableStock(event, "EXP")).isEqualTo(5L);
        Long sold = jdbc.queryForObject("SELECT sold_quantity FROM inventory_item WHERE event_id = ? AND sku = 'EXP'", Long.class, event);
        assertThat(sold).isZero();
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.confirm(r.reservationId())).isInstanceOf(ApiException.class);
    }

    /** TS-139: an order that crashed after its confirm and is retried later must reuse its seat, not take (or be refused) another. */
    @Test
    void afterTheConfirmedHashExpires_aRetriedReserveReusesTheSeat_evenWhenSoldOut() {
        String event = ev();
        service.loadStock(event, "LATE", 2);
        var first = service.reserve(event, "LATE", 1, "o-late-" + event);
        service.confirm(first.reservationId());
        rawRedis.delete("resv:" + first.reservationId());

        var again = service.reserve(event, "LATE", 1, "o-late-" + event);
        assertThat(again.reservationId()).isEqualTo(first.reservationId());
        assertThat(again.replay()).isTrue();
        assertThat(redis.availableStock(event, "LATE")).as("no second seat taken").isEqualTo(1L);

        var other = service.reserve(event, "LATE", 1, "o-other-" + event);
        service.confirm(other.reservationId());
        assertThat(redis.availableStock(event, "LATE")).isZero();
        assertThat(service.reserve(event, "LATE", 1, "o-late-" + event).replay()).as("sold out, but this order owns a seat").isTrue();
        service.confirm(first.reservationId());
        Long sold = jdbc.queryForObject("SELECT sold_quantity FROM inventory_item WHERE event_id = ? AND sku = 'LATE'", Long.class, event);
        assertThat(sold).isEqualTo(2L);
    }

    /** TS-139: while PostgreSQL has not recorded the sale, the Redis hash is its only proof and must outlive the short retention. */
    @Test
    void whenPostgresFailsDuringConfirm_theHashIsKeptLong_andCompensationGivesTheSeatBack() {
        String event = ev();
        service.loadStock(event, "PGDOWN", 3);
        var r = service.reserve(event, "PGDOWN", 1, "o-pgdown-" + event);
        jdbc.execute("ALTER TABLE reservation RENAME TO reservation_offline");
        try {
            org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.confirm(r.reservationId()))
                    .isInstanceOf(org.springframework.dao.DataAccessException.class);
        } finally {
            jdbc.execute("ALTER TABLE reservation_offline RENAME TO reservation");
        }
        assertThat(rawRedis.getExpire("resv:" + r.reservationId())).as("unrecorded confirm TTL, seconds").isGreaterThan(3600L);
        assertThat(service.compensate(r.reservationId())).isEqualTo(ReservationService.ReleaseOutcome.CONFIRMATION_CANCELLED);
        assertThat(redis.availableStock(event, "PGDOWN")).isEqualTo(3L);
    }

    @Test
    void confirmRefusalsCarryDistinctCodes_notFound_notActive_expired() throws Exception {
        String event = ev();
        service.loadStock(event, "R1", 5);
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.confirm(UUID.randomUUID().toString()))
                .isInstanceOfSatisfying(ApiException.class, e -> assertThat(e.code()).isEqualTo("RESERVATION_NOT_FOUND"));
        var released = service.reserve(event, "R1", 1, "o-r-" + event);
        service.release(released.reservationId());
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.confirm(released.reservationId()))
                .isInstanceOfSatisfying(ApiException.class, e -> assertThat(e.code()).isEqualTo("RESERVATION_NOT_ACTIVE"));
        var expiring = service.reserve(event, "R1", 1, "o-x-" + event);
        long deadline = System.currentTimeMillis() + 10_000;
        while (System.currentTimeMillis() < deadline && !"EXPIRED".equals(service.status(expiring.reservationId()))) Thread.sleep(100);
        org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.confirm(expiring.reservationId()))
                .isInstanceOfSatisfying(ApiException.class, e -> assertThat(e.code()).isEqualTo("RESERVATION_EXPIRED"));
    }

    // ---- TS-110: I3 conservation after a failover that loses the confirm transition ---------------------------

    @Test
    void holdWhoseConfirmTransitionWasLostInFailoverIsSettledNotRestored() throws Exception {
        String event = ev();
        service.loadStock(event, "I3", 5);
        var r = service.reserve(event, "I3", 1, "o-i3-" + event);
        service.confirm(r.reservationId());                       // sold in PG, Redis counter 4
        String member = r.reservationId() + "|" + InventoryRedis.stockKey(event, "I3") + "|1";
        // failover replays an older state: the hold is RESERVED again with its ZSET member, deadline already passed
        rawRedis.opsForHash().put(InventoryRedis.resvKey(r.reservationId()), "status", "RESERVED");
        rawRedis.expire(InventoryRedis.resvKey(r.reservationId()), java.time.Duration.ofSeconds(60));
        rawRedis.opsForZSet().add(InventoryRedis.EXPIRY_ZSET, member, System.currentTimeMillis() - 1000);
        long deadline = System.currentTimeMillis() + 10_000;
        while (System.currentTimeMillis() < deadline && rawRedis.opsForZSet().score(InventoryRedis.EXPIRY_ZSET, member) != null) Thread.sleep(100);
        assertThat(rawRedis.opsForZSet().score(InventoryRedis.EXPIRY_ZSET, member)).as("member left the ZSET").isNull();
        assertThat(redis.availableStock(event, "I3")).as("seat is sold: the counter must NOT grow back").isEqualTo(4L);
        assertThat(service.status(r.reservationId())).isEqualTo("CONFIRMED");
        // and an abandoned hold (no PG row) is still reclaimed
        var abandoned = service.reserve(event, "I3", 1, "o-ab-" + event);
        assertThat(redis.availableStock(event, "I3")).isEqualTo(3L);
        deadline = System.currentTimeMillis() + 10_000;
        while (System.currentTimeMillis() < deadline && redis.availableStock(event, "I3") < 4) Thread.sleep(100);
        assertThat(redis.availableStock(event, "I3")).isEqualTo(4L);
        assertThat(abandoned.reservationId()).isNotNull();
    }

    // ---- TS-101 follow-up 4: E4d run1 sold 589/600 - the watchdog double-counted lost-confirm holds -------------

    /** A confirm whose Redis transition a failover lost: PG has the sale, the new master still has the hold RESERVED. */
    private void loseConfirmTransition(String event, String sku, ReservationService.Reservation r, long deadlineMs) {
        String member = r.reservationId() + "|" + InventoryRedis.stockKey(event, sku) + "|1";
        rawRedis.opsForHash().put(InventoryRedis.resvKey(r.reservationId()), "status", "RESERVED");
        rawRedis.expire(InventoryRedis.resvKey(r.reservationId()), java.time.Duration.ofMinutes(5));
        rawRedis.opsForZSet().add(InventoryRedis.EXPIRY_ZSET, member, deadlineMs);
    }

    @Test
    void rebuildDoesNotCountALostConfirmHoldTwice_itIsAlreadyInSold() {
        String event = ev();
        service.loadStock(event, "DC", 20);
        for (int i = 0; i < 5; i++) {
            var r = service.reserve(event, "DC", 1, "o-dc-" + i + event);
            service.confirm(r.reservationId());                                   // sold 5, counter 15
            if (i < 3) loseConfirmTransition(event, "DC", r, System.currentTimeMillis() + 300_000); // 3 holds look live again
        }
        assertThat(redis.availableStock(event, "DC")).isEqualTo(15L);
        var v = service.rebuildStock(event, "DC", false);
        assertThat(v.live()).as("the 3 holds are sold in PostgreSQL: they are not live holds").isEqualTo(0L);
        assertThat(v.target()).as("total 20 - sold 5").isEqualTo(15L);
        assertThat(redis.availableStock(event, "DC")).as("clamp must not push the counter below the real free seats").isEqualTo(15L);
    }

    @Test
    void counterThatEndedBelowPgFreeSeatsIsRaisedOnlyAfterTheSameTargetIsSeenTwice_andNeverAboveIt() {
        String event = ev();
        service.loadStock(event, "RS", 20);
        for (int i = 0; i < 9; i++) service.confirm(service.reserve(event, "RS", 1, "o-rs-" + i + event).reservationId()); // sold 9 -> free 11
        redis.loadStock(event, "RS", 0);                                            // E4d run1: counter 0 although PG has 11 seats
        assertThat(service.raiseStockIfStable(event, "RS").raised()).as("first sighting only records the target").isFalse();
        assertThat(redis.availableStock(event, "RS")).isEqualTo(0L);
        var second = service.raiseStockIfStable(event, "RS");
        assertThat(second.raised()).isTrue();
        assertThat(redis.availableStock(event, "RS")).as("raised to total - sold - live, not above").isEqualTo(11L);
        assertThat(service.raiseStockIfStable(event, "RS").raised()).as("already right: nothing to do").isFalse();
        assertThat(redis.availableStock(event, "RS")).isEqualTo(11L);
    }

    @Test
    void raiseIsSkippedWhileTheTargetKeepsMoving_andAHoldTakenInBetweenIsNotOverwritten() {
        String event = ev();
        service.loadStock(event, "RM", 20);
        for (int i = 0; i < 9; i++) service.confirm(service.reserve(event, "RM", 1, "o-rm-" + i + event).reservationId());
        redis.loadStock(event, "RM", 0);
        service.raiseStockIfStable(event, "RM");                                    // records target 11
        redis.loadStock(event, "RM", 11);                                           // buyers arrive meanwhile
        service.confirm(service.reserve(event, "RM", 1, "o-rm-x" + event).reservationId()); // sold 10 -> target 10 now
        redis.loadStock(event, "RM", 0);
        assertThat(service.raiseStockIfStable(event, "RM").raised()).as("target moved 11 -> 10: not stable").isFalse();
        assertThat(redis.availableStock(event, "RM")).isEqualTo(0L);
        assertThat(service.raiseStockIfStable(event, "RM").raised()).isTrue();
        assertThat(redis.availableStock(event, "RM")).isEqualTo(10L);
    }

    @Test
    void raiseDoesNotCreateSeatsWhenLiveHoldsOrRealSalesAccountForThem_noOversellUnderConcurrency() throws Exception {
        String event = ev();
        service.loadStock(event, "RC", 30);
        redis.loadStock(event, "RC", 0);                                            // counter lost, PG: 0 sold
        service.raiseStockIfStable(event, "RC");
        java.util.concurrent.atomic.AtomicInteger confirmed = new java.util.concurrent.atomic.AtomicInteger();
        java.util.concurrent.atomic.AtomicInteger refused = new java.util.concurrent.atomic.AtomicInteger();
        runConcurrently(60, i -> {
            if (i == 0) service.raiseStockIfStable(event, "RC");                  // raise racing the buyers
            try {
                service.confirm(service.reserve(event, "RC", 1, "o-rc-" + i + event).reservationId());
                confirmed.incrementAndGet();
            } catch (ApiException e) {
                refused.incrementAndGet();
            }
        });
        assertThat(confirmed.get()).as("PostgreSQL cap").isLessThanOrEqualTo(30);
        assertThat(jdbc.queryForObject("SELECT sum(sold) FROM inventory_bucket WHERE event_id = ?", Long.class, event)).isEqualTo((long) confirmed.get());
        assertThat(redis.availableStock(event, "RC")).as("never negative, never above PG free").isBetween(0L, 30L - confirmed.get());
    }

    /**
     * Root cause of the flaky "expected 4 but was 5" above: the sweeper used to do (1) read due holds, (2) settle the ones
     * PostgreSQL proves sold, (3) restore EVERY due hold with a second, independent Redis call. A lost-confirm hold that
     * became visible (replayed by a failover, or its deadline passing) between (1) and (3) was restored although it was
     * sold: counter +1. The window is ~1 ms per tick, so a single run fails about once in a few hundred; this loop samples
     * every phase of the tick so the defect shows up reliably instead of rarely.
     */
    @Test
    void lostConfirmHoldAppearingAtAnyPhaseOfTheSweepTickIsSettledNeverRestored() throws Exception {
        String event = ev();
        int n = 300;
        service.loadStock(event, "PH", n);
        java.util.Random rnd = new java.util.Random(42);
        int wrong = 0;
        for (int i = 0; i < n; i++) {
            var r = service.reserve(event, "PH", 1, "o-ph-" + i);
            service.confirm(r.reservationId());                       // sold in PG, Redis counter n-1-i
            String member = r.reservationId() + "|" + InventoryRedis.stockKey(event, "PH") + "|1";
            Thread.sleep(rnd.nextInt(200));                           // land at a random phase of the 200 ms sweep tick
            rawRedis.opsForHash().put(InventoryRedis.resvKey(r.reservationId()), "status", "RESERVED");
            rawRedis.opsForZSet().add(InventoryRedis.EXPIRY_ZSET, member, System.currentTimeMillis() - 1000);
            long deadline = System.currentTimeMillis() + 10_000;
            while (System.currentTimeMillis() < deadline && rawRedis.opsForZSet().score(InventoryRedis.EXPIRY_ZSET, member) != null) Thread.sleep(5);
            if (redis.availableStock(event, "PH") != n - 1 - i) {
                wrong++;
                // heal so one miss does not shift every later comparison
                redis.loadStock(event, "PH", n - 1 - i);
            }
        }
        assertThat(wrong).as("sold seats given back by the sweeper (counter grew although PG says sold)").isZero();
    }

    @Test
    void redisConfirmedButPgNotRecorded_reportsConfirmingAndCompensationRestoresTheSeat() {
        String event = ev();
        service.loadStock(event, "HALF", 3);
        var r = service.reserve(event, "HALF", 1, "o-half-" + event);
        redis.confirm(r.reservationId(), 60);                      // the Redis gate passed, the PG step never ran (crash / pool timeout)
        assertThat(service.status(r.reservationId())).as("not durable yet -> the order service must not keep the order").isEqualTo("CONFIRMING");
        assertThat(service.compensate(r.reservationId())).isEqualTo(ReservationService.ReleaseOutcome.CONFIRMATION_CANCELLED);
        assertThat(redis.availableStock(event, "HALF")).isEqualTo(3L);
        assertThat(jdbc.queryForObject("SELECT sold_quantity FROM inventory_item WHERE event_id = ?", Long.class, event)).isZero();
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
