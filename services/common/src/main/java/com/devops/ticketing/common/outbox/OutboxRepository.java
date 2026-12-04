package com.devops.ticketing.common.outbox;

import com.devops.ticketing.common.event.EventEnvelope;
import org.springframework.jdbc.core.JdbcTemplate;

/**
 * Transactional outbox writer. Call inside the business transaction: the outbox row commits atomically
 * with the state change; {@link OutboxRelay} publishes it to Kafka afterwards (at-least-once).
 *
 * <pre>
 * CREATE TABLE outbox (id BIGSERIAL PRIMARY KEY, event_id UUID NOT NULL UNIQUE, topic VARCHAR(128) NOT NULL,
 *   aggregate_id VARCHAR(128) NOT NULL, payload TEXT NOT NULL, traceparent VARCHAR(64),
 *   created_at TIMESTAMPTZ NOT NULL DEFAULT now(), sent_at TIMESTAMPTZ);
 * </pre>
 */
public class OutboxRepository {
    private final JdbcTemplate jdbc;

    public OutboxRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public void save(String topic, EventEnvelope envelope) {
        jdbc.update(
                "INSERT INTO outbox(event_id, topic, aggregate_id, payload, traceparent) VALUES (?,?,?,?,?)",
                envelope.eventId(), topic, envelope.aggregateId(), envelope.toJson(), envelope.traceparent());
    }
}
