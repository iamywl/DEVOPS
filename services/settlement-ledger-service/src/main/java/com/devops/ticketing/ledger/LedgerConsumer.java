package com.devops.ticketing.ledger;

import com.devops.ticketing.common.event.EventEnvelope;
import com.devops.ticketing.common.event.Topics;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;

@Component
public class LedgerConsumer {
    static final String GROUP = "settlement-ledger";
    private final LedgerPostingService service;

    public LedgerConsumer(LedgerPostingService service) {
        this.service = service;
    }

    @KafkaListener(topics = Topics.ORDER_PAID, groupId = GROUP, containerFactory = "mainKafkaListenerContainerFactory")
    public void onMessage(ConsumerRecord<String, String> record) {
        service.handleOrderPaid(EventEnvelope.fromJson(record.value()));
    }

    @KafkaListener(topics = Topics.ORDER_PAID + Topics.RETRY_SUFFIX, groupId = GROUP, containerFactory = "retryKafkaListenerContainerFactory")
    public void onRetry(ConsumerRecord<String, String> record) {
        service.handleOrderPaid(EventEnvelope.fromJson(record.value()));
    }
}
