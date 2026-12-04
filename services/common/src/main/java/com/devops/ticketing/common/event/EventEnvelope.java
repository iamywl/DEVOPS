package com.devops.ticketing.common.event;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.fasterxml.jackson.databind.json.JsonMapper;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import java.time.Instant;
import java.util.UUID;

/**
 * Event envelope shared by all services (contract section 5):
 * {@code { eventId, eventType, occurredAt, aggregateId, traceparent, payload }}.
 * Consumers de-duplicate on {@code eventId}.
 */
public record EventEnvelope(
        UUID eventId,
        String eventType,
        Instant occurredAt,
        String aggregateId,
        String traceparent,
        JsonNode payload) {

    private static final ObjectMapper MAPPER = JsonMapper.builder()
            .addModule(new JavaTimeModule())
            .disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS)
            .build();

    public static EventEnvelope of(String eventType, String aggregateId, String traceparent, Object payload) {
        return new EventEnvelope(
                UUID.randomUUID(), eventType, Instant.now(), aggregateId, traceparent, MAPPER.valueToTree(payload));
    }

    /** Deterministic eventId variant: a retried/taken-over operation re-emits the SAME event id (outbox UNIQUE + consumer dedup). */
    public static EventEnvelope of(UUID eventId, String eventType, String aggregateId, String traceparent, Object payload) {
        return new EventEnvelope(eventId, eventType, Instant.now(), aggregateId, traceparent, MAPPER.valueToTree(payload));
    }

    public String toJson() {
        try {
            return MAPPER.writeValueAsString(this);
        } catch (com.fasterxml.jackson.core.JsonProcessingException e) {
            throw new IllegalStateException("cannot serialize envelope " + eventId, e);
        }
    }

    public static EventEnvelope fromJson(String json) {
        try {
            EventEnvelope e = MAPPER.readValue(json, EventEnvelope.class);
            if (e.eventId() == null || e.eventType() == null) {
                throw new IllegalArgumentException("envelope missing eventId/eventType");
            }
            return e;
        } catch (com.fasterxml.jackson.core.JsonProcessingException ex) {
            throw new IllegalArgumentException("malformed event envelope: " + ex.getOriginalMessage(), ex);
        }
    }
}
