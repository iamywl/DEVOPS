package com.devops.ticketing.audit;

import com.devops.ticketing.common.event.EventEnvelope;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;

/** Consumer group {@code notification-audit}: parallelism = listener concurrency x replicas (<= partitions). */
@Component
public class AuditConsumer {
    static final String GROUP = "notification-audit";
    private final AuditService service;

    public AuditConsumer(AuditService service) {
        this.service = service;
    }

    @KafkaListener(topics = {"order.created", "order.paid", "payment.failed", "inventory.released", "ledger.posted"},
            groupId = GROUP, containerFactory = "mainKafkaListenerContainerFactory")
    public void onMessage(ConsumerRecord<String, String> r) {
        service.process(r.topic(), r.partition(), r.offset(), EventEnvelope.fromJson(r.value()));
    }

    @KafkaListener(topics = {"order.paid.retry", "payment.failed.retry", "ledger.posted.retry"},
            groupId = GROUP, containerFactory = "retryKafkaListenerContainerFactory")
    public void onRetry(ConsumerRecord<String, String> r) {
        service.process(r.topic(), r.partition(), r.offset(), EventEnvelope.fromJson(r.value()));
    }
}
