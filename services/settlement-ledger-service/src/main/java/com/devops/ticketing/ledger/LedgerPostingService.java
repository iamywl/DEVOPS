package com.devops.ticketing.ledger;

import com.devops.ticketing.common.event.EventEnvelope;
import com.devops.ticketing.common.event.Topics;
import com.devops.ticketing.common.idempotency.IdempotentConsumer;
import com.devops.ticketing.common.outbox.OutboxRepository;
import com.devops.ticketing.common.trace.Traceparents;
import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.tracing.Tracer;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.Set;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * Consumes {@code order.paid}. Everything below commits as ONE transaction:
 * processed_events (dedup) + projection + journal_entry + postings + outbox(ledger.posted).
 * A duplicate eventId is a no-op; the balance of the journal is re-verified by the database at COMMIT.
 */
@Service
public class LedgerPostingService {
    private static final Logger log = LoggerFactory.getLogger(LedgerPostingService.class);
    static final String CONSUMER = "settlement-ledger";

    private final JdbcTemplate jdbc;
    private final TransactionTemplate tx;
    private final IdempotentConsumer idempotent;
    private final OutboxRepository outbox;
    private final LedgerProperties props;
    private final MeterRegistry meters;
    private final Tracer tracer;
    private final Set<String> knownPartitions = ConcurrentHashMap.newKeySet();

    public LedgerPostingService(JdbcTemplate jdbc, TransactionTemplate tx, OutboxRepository outbox, LedgerProperties props,
                                MeterRegistry meters, ObjectProvider<Tracer> tracer) {
        this.jdbc = jdbc;
        this.tx = tx;
        this.idempotent = new IdempotentConsumer(jdbc, CONSUMER);
        this.outbox = outbox;
        this.props = props;
        this.meters = meters;
        this.tracer = tracer.getIfAvailable();
    }

    /** @return true if posted, false if the event was a duplicate */
    public boolean handleOrderPaid(EventEnvelope event) {
        var p = event.payload();
        if (p == null || !p.hasNonNull("orderId") || !p.hasNonNull("amount")) {
            throw new IllegalArgumentException("order.paid payload missing orderId/amount, eventId=" + event.eventId());
        }
        String orderId = p.get("orderId").asText();
        BigDecimal amount = new BigDecimal(p.get("amount").asText());
        String currency = p.path("currency").asText("KRW");
        Instant paidAt = p.hasNonNull("paidAt") ? Instant.parse(p.get("paidAt").asText()) : event.occurredAt();
        LocalDate date = paidAt.atZone(props.businessZone()).toLocalDate();
        Journal journal = Journal.forPaidOrder(orderId, amount, props.feeRate());

        ensurePartition(date); // own autocommit statement: DDL is committed before (and independent of) the posting TX
        Boolean posted = tx.execute(status -> {
            if (!idempotent.firstTime(event.eventId())) return false;
            UUID journalId = UUID.randomUUID();
            jdbc.update("INSERT INTO order_paid_projection(order_id, event_id, amount, currency, paid_at, paid_date) VALUES (?,?,?,?,?,?)",
                    orderId, event.eventId(), journal.total(), currency, java.sql.Timestamp.from(paidAt), date);
            jdbc.update("INSERT INTO journal_entry(id, event_id, order_id, entry_date, currency, total_amount, description) VALUES (?,?,?,?,?,?,?)",
                    journalId, event.eventId(), orderId, date, currency, journal.total(), "Order paid " + orderId);
            for (Journal.Line l : journal.lines()) {
                jdbc.update("INSERT INTO ledger_posting(journal_entry_id, order_id, account_code, direction, amount, posting_date) VALUES (?,?,?,?,?,?)",
                        journalId, orderId, l.account(), l.direction().name(), l.amount(), date);
            }
            Map<String, Object> out = new LinkedHashMap<>();
            out.put("orderId", orderId);
            out.put("journalEntryId", journalId.toString());
            out.put("amount", journal.total());
            out.put("currency", currency);
            out.put("entryDate", date.toString());
            out.put("debitTotal", journal.debit());
            out.put("creditTotal", journal.credit());
            outbox.save(Topics.LEDGER_POSTED, EventEnvelope.of(
                    com.devops.ticketing.common.idempotency.Hashes.deterministicUuid("ledger.posted|" + event.eventId()),
                    "LedgerPosted", orderId, Traceparents.current(tracer), out));
            return true;
        });
        if (Boolean.TRUE.equals(posted)) {
            meters.counter("ledger.journal.posted").increment();
            return true;
        }
        meters.counter("ledger.event.duplicate").increment();
        log.info("duplicate order.paid {} ignored", event.eventId());
        return false;
    }

    /** Creates the month partition if needed (SQL function is idempotent; the in-memory set avoids a round trip). Not called inside a TX. */
    void ensurePartition(LocalDate date) {
        String month = date.withDayOfMonth(1).toString();
        if (knownPartitions.contains(month)) return;
        jdbc.queryForObject("SELECT ensure_ledger_partition(?)", String.class, date);
        knownPartitions.add(month);
    }
}
