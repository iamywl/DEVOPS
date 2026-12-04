package com.devops.ticketing.common.kafka;

import com.devops.ticketing.common.event.Topics;
import com.fasterxml.jackson.core.JsonProcessingException;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import java.util.Set;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.apache.kafka.common.TopicPartition;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.core.KafkaOperations;
import org.springframework.kafka.listener.ConsumerRecordRecoverer;
import org.springframework.kafka.listener.DeadLetterPublishingRecoverer;
import org.springframework.kafka.listener.DefaultErrorHandler;
import org.springframework.util.backoff.FixedBackOff;

/**
 * Failure routing: {@code <topic>} --(in-place retries)--> {@code <topic>.retry} --(delayed retries)--> {@code <topic>.dlq}.
 * Topics are provisioned by Strimzi (auto-creation is disabled), so routing only targets topics that exist in
 * the contract; for any other topic the record is logged + counted and skipped (never blocks the partition).
 */
public final class RetryDlqSupport {
    private static final Logger log = LoggerFactory.getLogger(RetryDlqSupport.class);

    private RetryDlqSupport() {}

    /** Pure routing decision, unit-testable. @return destination topic or null when the record must be dropped */
    public static String destination(String topic, Set<String> retryCapable, Set<String> dlqOnly) {
        if (topic.endsWith(Topics.RETRY_SUFFIX)) {
            String base = topic.substring(0, topic.length() - Topics.RETRY_SUFFIX.length());
            return retryCapable.contains(base) ? base + Topics.DLQ_SUFFIX : null;
        }
        if (topic.endsWith(Topics.DLQ_SUFFIX)) return null;
        if (retryCapable.contains(topic)) return topic + Topics.RETRY_SUFFIX;
        if (dlqOnly.contains(topic)) return topic + Topics.DLQ_SUFFIX;
        return null;
    }

    public static DefaultErrorHandler errorHandler(KafkaOperations<Object, Object> ops, MeterRegistry meters,
                                                   Set<String> retryCapable, Set<String> dlqOnly,
                                                   long backoffMs, long maxAttempts) {
        DeadLetterPublishingRecoverer dlpr = new DeadLetterPublishingRecoverer(ops,
                (rec, ex) -> new TopicPartition(destination(rec.topic(), retryCapable, dlqOnly), -1));
        Counter dropped = Counter.builder("kafka.consumer.dropped").description("records dropped: no retry/dlq topic").register(meters);
        Counter routed = Counter.builder("kafka.consumer.routed").description("records routed to retry/dlq").register(meters);
        ConsumerRecordRecoverer recoverer = (ConsumerRecord<?, ?> rec, Exception ex) -> {
            String dest = destination(rec.topic(), retryCapable, dlqOnly);
            if (dest == null) {
                dropped.increment();
                log.error("no retry/dlq topic for {} offset={} key={}; record skipped: {}", rec.topic(), rec.offset(), rec.key(), ex.toString());
                return;
            }
            routed.increment();
            log.warn("routing {}-{}@{} to {} after failure: {}", rec.topic(), rec.partition(), rec.offset(), dest, ex.toString());
            dlpr.accept(rec, ex);
        };
        DefaultErrorHandler h = new DefaultErrorHandler(recoverer, new FixedBackOff(backoffMs, Math.max(0, maxAttempts - 1)));
        h.addNotRetryableExceptions(IllegalArgumentException.class, JsonProcessingException.class);
        return h;
    }
}
