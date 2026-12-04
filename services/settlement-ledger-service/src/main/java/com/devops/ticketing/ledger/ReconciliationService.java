package com.devops.ticketing.ledger;

import com.fasterxml.jackson.databind.ObjectMapper;
import io.micrometer.core.instrument.MeterRegistry;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicLong;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;

/**
 * Automatic reconciliation of paid orders (event-fed projection) against the double-entry ledger.
 * Detects: ORDER_WITHOUT_JOURNAL, JOURNAL_WITHOUT_ORDER, AMOUNT_MISMATCH (projection vs debit leg) and
 * UNBALANCED_ENTRY (debit != credit). The query API reads the replica; the batch/internal trigger runs on
 * the primary (no replica lag) and persists the run.
 */
@Service
public class ReconciliationService {
    private static final Logger log = LoggerFactory.getLogger(ReconciliationService.class);

    public record Mismatch(String orderId, String type, BigDecimal projectedAmount, BigDecimal ledgerDebit, BigDecimal ledgerCredit) {}

    public record Report(LocalDate date, int orderCount, BigDecimal projectionTotal, BigDecimal ledgerDebitTotal,
                         BigDecimal ledgerCreditTotal, BigDecimal difference, boolean ledgerBalanced, boolean consistent,
                         List<Mismatch> mismatches) {}

    private static final String MISMATCH_SQL = """
            WITH p AS (SELECT order_id, amount FROM order_paid_projection WHERE paid_date = ?),
                 l AS (SELECT order_id,
                              SUM(amount) FILTER (WHERE direction = 'D') AS debit,
                              SUM(amount) FILTER (WHERE direction = 'C') AS credit
                         FROM ledger_posting WHERE posting_date = ? GROUP BY order_id)
            SELECT COALESCE(p.order_id, l.order_id), p.amount, l.debit, l.credit
              FROM p FULL OUTER JOIN l ON p.order_id = l.order_id
             WHERE p.order_id IS NULL OR l.order_id IS NULL
                OR p.amount IS DISTINCT FROM l.debit
                OR l.debit IS DISTINCT FROM l.credit
             ORDER BY 1
            """;

    private final JdbcTemplate write;
    private final JdbcTemplate read;
    private final ObjectMapper mapper;
    private final AtomicLong lastMismatchCount = new AtomicLong();
    private final LedgerProperties props;

    public ReconciliationService(JdbcTemplate write, @Qualifier("readJdbcTemplate") JdbcTemplate read, ObjectMapper mapper,
                                 MeterRegistry meters, LedgerProperties props) {
        this.write = write;
        this.read = read;
        this.mapper = mapper;
        this.props = props;
        meters.gauge("ledger.reconciliation.mismatches", lastMismatchCount);
    }

    public Report report(LocalDate date) {
        return compute(read, date);
    }

    /** Runs on the primary and records the outcome in reconciliation_run. */
    public Report reconcileAndStore(LocalDate date) {
        Report r = compute(write, date);
        try {
            write.update("INSERT INTO reconciliation_run(business_date, status, order_count, projection_total, ledger_debit_total, "
                            + "ledger_credit_total, mismatch_count, details) VALUES (?,?,?,?,?,?,?,?::jsonb)",
                    date, r.consistent() ? "MATCHED" : "MISMATCH", r.orderCount(), r.projectionTotal(), r.ledgerDebitTotal(),
                    r.ledgerCreditTotal(), r.mismatches().size(), mapper.writeValueAsString(r.mismatches()));
        } catch (com.fasterxml.jackson.core.JsonProcessingException e) {
            throw new IllegalStateException(e);
        }
        lastMismatchCount.set(r.mismatches().size());
        if (!r.consistent()) log.error("RECONCILIATION MISMATCH date={} mismatches={} diff={}", date, r.mismatches().size(), r.difference());
        return r;
    }

    @Scheduled(cron = "${ledger.reconcile-cron:0 30 3 * * *}", zone = "${ledger.business-zone:Asia/Seoul}")
    public void nightly() {
        LocalDate yesterday = LocalDate.now(props.businessZone()).minusDays(1);
        Report r = reconcileAndStore(yesterday);
        log.info("nightly reconciliation {} consistent={} orders={}", yesterday, r.consistent(), r.orderCount());
    }

    private Report compute(JdbcTemplate jdbc, LocalDate date) {
        BigDecimal[] proj = jdbc.queryForObject(
                "SELECT count(*), COALESCE(SUM(amount), 0) FROM order_paid_projection WHERE paid_date = ?",
                (rs, i) -> new BigDecimal[] {BigDecimal.valueOf(rs.getLong(1)), rs.getBigDecimal(2)}, date);
        BigDecimal[] led = jdbc.queryForObject(
                "SELECT COALESCE(SUM(amount) FILTER (WHERE direction = 'D'), 0), COALESCE(SUM(amount) FILTER (WHERE direction = 'C'), 0) "
                        + "FROM ledger_posting WHERE posting_date = ?",
                (rs, i) -> new BigDecimal[] {rs.getBigDecimal(1), rs.getBigDecimal(2)}, date);
        List<Mismatch> mismatches = new ArrayList<>(jdbc.query(MISMATCH_SQL, (rs, i) -> {
            BigDecimal projected = rs.getBigDecimal(2);
            BigDecimal debit = rs.getBigDecimal(3);
            BigDecimal credit = rs.getBigDecimal(4);
            String type = projected == null ? "JOURNAL_WITHOUT_ORDER"
                    : debit == null ? "ORDER_WITHOUT_JOURNAL"
                    : debit.compareTo(credit == null ? BigDecimal.valueOf(-1) : credit) != 0 ? "UNBALANCED_ENTRY"
                    : "AMOUNT_MISMATCH";
            return new Mismatch(rs.getString(1), type, projected, debit, credit);
        }, date, date));
        BigDecimal diff = proj[1].subtract(led[0]);
        boolean balanced = led[0].compareTo(led[1]) == 0;
        return new Report(date, proj[0].intValue(), proj[1], led[0], led[1], diff, balanced,
                balanced && diff.signum() == 0 && mismatches.isEmpty(), mismatches);
    }
}
