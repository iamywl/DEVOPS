package com.devops.ticketing.common.idempotency;

import java.util.UUID;
import java.util.function.Supplier;
import org.springframework.jdbc.core.JdbcTemplate;

/**
 * Idempotent-consumer helper backed by a {@code processed_events(event_id, consumer)} table
 * (primary key on both). It must be called inside the same DB transaction as the business write,
 * so "processed" and "effect" commit or roll back together.
 */
public class IdempotentConsumer {

    private final JdbcTemplate jdbc;
    private final String consumerName;

    public IdempotentConsumer(JdbcTemplate jdbc, String consumerName) {
        this.jdbc = jdbc;
        this.consumerName = consumerName;
    }

    /** @return true exactly once per (eventId, consumer); concurrent duplicates block on the PK until the winner commits. */
    public boolean firstTime(UUID eventId) {
        return jdbc.update(
                        "INSERT INTO processed_events(event_id, consumer, processed_at) VALUES (?, ?, now()) ON CONFLICT DO NOTHING",
                        eventId, consumerName)
                == 1;
    }

    /** Runs {@code action} only when the event has not been seen. Must be invoked inside a transaction. */
    public boolean runOnce(UUID eventId, Runnable action) {
        if (!firstTime(eventId)) return false;
        action.run();
        return true;
    }

    public <T> T runOnce(UUID eventId, Supplier<T> action, T duplicateResult) {
        return firstTime(eventId) ? action.get() : duplicateResult;
    }
}
