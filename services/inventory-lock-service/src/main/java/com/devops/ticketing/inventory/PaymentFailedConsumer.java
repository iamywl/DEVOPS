package com.devops.ticketing.inventory;

import com.devops.ticketing.common.event.EventEnvelope;
import com.devops.ticketing.common.event.Topics;
import com.devops.ticketing.common.idempotency.IdempotentConsumer;
import com.devops.ticketing.common.outbox.OutboxRepository;
import com.devops.ticketing.common.trace.Traceparents;
import io.micrometer.tracing.Tracer;
import java.util.Map;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * Saga compensation: {@code payment.failed} -> release the reservation -> emit {@code inventory.released}.
 * One DB transaction covers processed_events + outbox, and the Redis restore is idempotent (ZREM-gated),
 * so redelivery and duplicates are safe at every step.
 */
@Component
public class PaymentFailedConsumer {
    private static final Logger log = LoggerFactory.getLogger(PaymentFailedConsumer.class);
    static final String GROUP = "inventory-compensation";

    private final ReservationService reservations;
    private final IdempotentConsumer idempotent;
    private final OutboxRepository outbox;
    private final TransactionTemplate tx;
    private final Tracer tracer;

    public PaymentFailedConsumer(ReservationService reservations, JdbcTemplate jdbc, OutboxRepository outbox,
                                 TransactionTemplate tx, ObjectProvider<Tracer> tracer) {
        this.reservations = reservations;
        this.idempotent = new IdempotentConsumer(jdbc, GROUP);
        this.outbox = outbox;
        this.tx = tx;
        this.tracer = tracer.getIfAvailable();
    }

    @KafkaListener(topics = Topics.PAYMENT_FAILED, groupId = GROUP, containerFactory = "mainKafkaListenerContainerFactory")
    public void onMessage(ConsumerRecord<String, String> record) {
        handle(record.value());
    }

    @KafkaListener(topics = Topics.PAYMENT_FAILED + Topics.RETRY_SUFFIX, groupId = GROUP, containerFactory = "retryKafkaListenerContainerFactory")
    public void onRetry(ConsumerRecord<String, String> record) {
        handle(record.value());
    }

    /** Package-visible for tests. @return true when the event was processed (false = duplicate) */
    boolean handle(String json) {
        EventEnvelope event = EventEnvelope.fromJson(json);
        String reservationId = event.payload() == null ? null : event.payload().path("reservationId").asText(null);
        if (reservationId == null) throw new IllegalArgumentException("payment.failed without reservationId, eventId=" + event.eventId());
        String orderId = event.aggregateId();
        Boolean processed = tx.execute(status -> {
            if (!idempotent.firstTime(event.eventId())) {
                log.info("duplicate payment.failed {} ignored", event.eventId());
                return false;
            }
            ReservationService.ReleaseOutcome outcome = reservations.compensate(reservationId);
            outbox.save(Topics.INVENTORY_RELEASED, EventEnvelope.of("InventoryReleased", orderId, Traceparents.current(tracer),
                    Map.of("orderId", orderId, "reservationId", reservationId, "outcome", outcome.name(),
                            "reason", event.payload().path("reason").asText("PAYMENT_FAILED"))));
            return true;
        });
        return Boolean.TRUE.equals(processed);
    }
}
