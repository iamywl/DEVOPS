package com.devops.ticketing.ledger;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.devops.ticketing.common.event.EventEnvelope;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

/** Ledger error = 0 against real PostgreSQL 17 (partitions, deferred balance trigger). Needs Docker. */
@Tag("integration")
@Testcontainers
@SpringBootTest(properties = {"spring.kafka.listener.auto-startup=false", "platform.outbox.relay.enabled=false"})
class LedgerPostingIT {

    @Container
    static final PostgreSQLContainer PG = new PostgreSQLContainer("postgres:17.12-alpine");

    @DynamicPropertySource
    static void props(DynamicPropertyRegistry r) {
        r.add("spring.datasource.url", PG::getJdbcUrl);
        r.add("spring.datasource.username", PG::getUsername);
        r.add("spring.datasource.password", PG::getPassword);
        r.add("ledger.read-datasource.url", PG::getJdbcUrl);
        r.add("ledger.read-datasource.username", PG::getUsername);
        r.add("ledger.read-datasource.password", PG::getPassword);
    }

    @Autowired LedgerPostingService posting;
    @Autowired ReconciliationService reconciliation;
    @Autowired JdbcTemplate jdbc;
    @Autowired TransactionTemplate tx;
    @Autowired LedgerProperties props;

    @BeforeEach
    void clean() {
        jdbc.execute("TRUNCATE ledger_posting, journal_entry, order_paid_projection, processed_events, outbox, reconciliation_run CASCADE");
    }

    private EventEnvelope paid(UUID eventId, String orderId, String amount, Instant paidAt) {
        return EventEnvelope.of(eventId, "OrderPaid", orderId, null,
                Map.of("orderId", orderId, "amount", new BigDecimal(amount), "currency", "KRW", "paidAt", paidAt.toString(), "userId", "u1"));
    }

    @Test
    void sameEventDeliveredConcurrentlyPostsExactlyOneJournal() throws Exception {
        UUID eventId = UUID.randomUUID();
        EventEnvelope e = paid(eventId, "order-dup", "100000.00", Instant.now());
        List<Boolean> results = concurrently(16, i -> posting.handleOrderPaid(e));
        assertThat(results.stream().filter(b -> b)).as("only one delivery is applied").hasSize(1);
        assertThat(count("journal_entry")).isEqualTo(1);
        assertThat(count("ledger_posting")).isEqualTo(3);
        assertThat(count("order_paid_projection")).isEqualTo(1);
        assertThat(count("outbox")).as("one ledger.posted").isEqualTo(1);
    }

    @Test
    void hundredOrdersReconcileWithZeroDifference() throws Exception {
        Instant now = Instant.now();
        concurrently(100, i -> posting.handleOrderPaid(paid(UUID.randomUUID(), "order-" + i, (10_000 + i * 137) + ".00", now)));
        LocalDate today = now.atZone(props.businessZone()).toLocalDate();

        var report = reconciliation.reconcileAndStore(today);
        assertThat(report.orderCount()).isEqualTo(100);
        assertThat(report.mismatches()).isEmpty();
        assertThat(report.difference()).isEqualByComparingTo("0");
        assertThat(report.ledgerDebitTotal()).isEqualByComparingTo(report.ledgerCreditTotal());
        assertThat(report.consistent()).isTrue();
        assertThat(reconciliation.report(today).consistent()).as("replica read path").isTrue();
        assertThat(jdbc.queryForObject("SELECT status FROM reconciliation_run ORDER BY id DESC LIMIT 1", String.class)).isEqualTo("MATCHED");
    }

    @Test
    void reconciliationDetectsTampering() {
        Instant now = Instant.now();
        posting.handleOrderPaid(paid(UUID.randomUUID(), "order-a", "50000.00", now));
        posting.handleOrderPaid(paid(UUID.randomUUID(), "order-b", "70000.00", now));
        jdbc.update("UPDATE order_paid_projection SET amount = 70001.00 WHERE order_id = 'order-b'");
        jdbc.update("DELETE FROM order_paid_projection WHERE order_id = 'order-a'");

        var report = reconciliation.report(now.atZone(props.businessZone()).toLocalDate());
        assertThat(report.consistent()).isFalse();
        assertThat(report.mismatches()).extracting(ReconciliationService.Mismatch::orderId, ReconciliationService.Mismatch::type)
                .containsExactlyInAnyOrder(
                        org.assertj.core.api.Assertions.tuple("order-a", "JOURNAL_WITHOUT_ORDER"),
                        org.assertj.core.api.Assertions.tuple("order-b", "AMOUNT_MISMATCH"));
    }

    @Test
    void databaseRefusesAnUnbalancedJournalAtCommit() {
        LocalDate d = LocalDate.now();
        jdbc.queryForObject("SELECT ensure_ledger_partition(?)", String.class, d);
        assertThatThrownBy(() -> tx.executeWithoutResult(s -> {
            UUID id = UUID.randomUUID();
            jdbc.update("INSERT INTO journal_entry(id, event_id, order_id, entry_date, currency, total_amount) VALUES (?,?,?,?,?,?)",
                    id, UUID.randomUUID(), "order-bad", d, "KRW", new BigDecimal("100.00"));
            jdbc.update("INSERT INTO ledger_posting(journal_entry_id, order_id, account_code, direction, amount, posting_date) VALUES (?,?,?,?,?,?)",
                    id, "order-bad", "1100", "D", new BigDecimal("100.00"), d);
            jdbc.update("INSERT INTO ledger_posting(journal_entry_id, order_id, account_code, direction, amount, posting_date) VALUES (?,?,?,?,?,?)",
                    id, "order-bad", "4000", "C", new BigDecimal("99.99"), d);
        })).hasMessageContaining("not balanced");
        assertThat(count("journal_entry")).isZero();
        assertThat(count("ledger_posting")).isZero();
    }

    @Test
    void postedLinesAreAppendOnly() {
        posting.handleOrderPaid(paid(UUID.randomUUID(), "order-ao", "1000.00", Instant.now()));
        assertThatThrownBy(() -> jdbc.update("UPDATE ledger_posting SET amount = amount + 1")).hasMessageContaining("append-only");
        assertThatThrownBy(() -> jdbc.update("DELETE FROM ledger_posting")).hasMessageContaining("append-only");
    }

    @Test
    void postingIntoAMonthWithoutAPartitionCreatesIt() {
        Instant old = Instant.parse("2025-02-14T03:00:00Z");
        posting.handleOrderPaid(paid(UUID.randomUUID(), "order-old", "12345.00", old));
        assertThat(jdbc.queryForObject("SELECT count(*) FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid WHERE c.relname = 'ledger_posting_202502'", Integer.class))
                .isEqualTo(1);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM ledger_posting_202502", Integer.class)).isEqualTo(3);
    }

    @Test
    void flywayPrecreatedCurrentAndFuturePartitions() {
        Integer n = jdbc.queryForObject("SELECT count(*) FROM pg_inherits i JOIN pg_class p ON p.oid = i.inhparent WHERE p.relname = 'ledger_posting'", Integer.class);
        assertThat(n).isGreaterThanOrEqualTo(13);
    }

    private int count(String t) {
        return jdbc.queryForObject("SELECT count(*) FROM " + t, Integer.class);
    }

    private interface Call<T> { T run(int i) throws Exception; }

    private static <T> List<T> concurrently(int n, Call<T> call) throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(Math.min(n, 32));
        CountDownLatch go = new CountDownLatch(1);
        List<Future<T>> fs = new ArrayList<>();
        for (int i = 0; i < n; i++) {
            final int idx = i;
            fs.add(pool.submit(() -> {
                go.await();
                return call.run(idx);
            }));
        }
        go.countDown();
        List<T> out = new ArrayList<>();
        for (Future<T> f : fs) out.add(f.get());
        pool.shutdown();
        return out;
    }
}
