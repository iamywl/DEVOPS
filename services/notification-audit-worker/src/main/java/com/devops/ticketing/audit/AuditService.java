package com.devops.ticketing.audit;

import com.devops.ticketing.common.event.EventEnvelope;
import com.devops.ticketing.common.event.Topics;
import com.devops.ticketing.common.trace.Traceparents;
import io.micrometer.core.instrument.MeterRegistry;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Idempotent consumer: the UNIQUE(event_id) insert into audit_log is the dedup gate. Audit row and the
 * notification record commit atomically; if the (simulated) send throws, the whole TX rolls back and the
 * record is retried / routed to {@code <topic>.retry} -> {@code <topic>.dlq}.
 */
@Service
public class AuditService {
    private static final Logger log = LoggerFactory.getLogger(AuditService.class);

    private final JdbcTemplate jdbc;
    private final NotificationSender sender;
    private final MeterRegistry meters;

    public AuditService(JdbcTemplate jdbc, NotificationSender sender, MeterRegistry meters) {
        this.jdbc = jdbc;
        this.sender = sender;
        this.meters = meters;
    }

    /** @return true if newly audited, false if duplicate */
    @Transactional
    public boolean process(String topic, int partition, long offset, EventEnvelope e) {
        String baseTopic = topic.endsWith(Topics.RETRY_SUFFIX) ? topic.substring(0, topic.length() - Topics.RETRY_SUFFIX.length()) : topic;
        int inserted = jdbc.update(
                "INSERT INTO audit_log(event_id, event_type, aggregate_id, topic, kafka_partition, kafka_offset, trace_id, payload, occurred_at) "
                        + "VALUES (?,?,?,?,?,?,?,?::jsonb,?) ON CONFLICT (event_id) DO NOTHING",
                e.eventId(), e.eventType(), e.aggregateId(), baseTopic, partition, offset, Traceparents.traceId(e.traceparent()),
                e.payload() == null ? "{}" : e.payload().toString(), java.sql.Timestamp.from(e.occurredAt()));
        if (inserted == 0) {
            meters.counter("audit.duplicate", "topic", baseTopic).increment();
            log.info("duplicate event {} ({}) ignored", e.eventId(), e.eventType());
            return false;
        }
        String subject = switch (baseTopic) {
            case Topics.ORDER_PAID -> "Your order " + e.aggregateId() + " is confirmed";
            case Topics.PAYMENT_FAILED -> "Payment failed for order " + e.aggregateId();
            default -> null;
        };
        if (subject != null) {
            String recipient = e.payload() == null ? "unknown" : e.payload().path("userId").asText("unknown");
            sender.send(recipient, subject);
            jdbc.update("INSERT INTO notification_log(event_id, channel, recipient, subject, status) VALUES (?, 'SIMULATED', ?, ?, 'SENT') ON CONFLICT DO NOTHING",
                    e.eventId(), recipient, subject);
        }
        meters.counter("audit.recorded", "topic", baseTopic).increment();
        return true;
    }
}
