package com.devops.ticketing.common.kafka;

import com.devops.ticketing.common.event.Topics;
import io.micrometer.core.instrument.MeterRegistry;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.AutoConfiguration;
import org.springframework.boot.autoconfigure.condition.ConditionalOnClass;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.autoconfigure.kafka.ConcurrentKafkaListenerContainerFactoryConfigurer;
import org.springframework.boot.autoconfigure.kafka.KafkaAutoConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.kafka.config.ConcurrentKafkaListenerContainerFactory;
import org.springframework.kafka.core.ConsumerFactory;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.kafka.listener.RecordInterceptor;

/**
 * Creates two listener container factories used by consumer services:
 * <ul>
 *   <li>{@code mainKafkaListenerContainerFactory}: few quick retries, then publish to {@code <topic>.retry}</li>
 *   <li>{@code retryKafkaListenerContainerFactory}: waits {@code retry-delay-ms}, retries again, then {@code <topic>.dlq}</li>
 * </ul>
 * Enabled with {@code platform.kafka.retry.enabled=true}.
 */
@AutoConfiguration(after = KafkaAutoConfiguration.class)
@ConditionalOnClass(KafkaTemplate.class)
@ConditionalOnProperty(name = "platform.kafka.retry.enabled", havingValue = "true")
public class PlatformKafkaAutoConfiguration {

    private static Set<String> csv(String s) {
        Set<String> out = new HashSet<>();
        Arrays.stream(s.split(",")).map(String::trim).filter(x -> !x.isEmpty()).forEach(out::add);
        return out;
    }

    @Bean(name = "mainKafkaListenerContainerFactory")
    ConcurrentKafkaListenerContainerFactory<Object, Object> mainKafkaListenerContainerFactory(
            ConcurrentKafkaListenerContainerFactoryConfigurer configurer, ConsumerFactory<Object, Object> cf,
            KafkaTemplate<Object, Object> template, MeterRegistry meters,
            @Value("${platform.kafka.retry.retry-capable-topics:" + "order.paid,payment.failed,ledger.posted" + "}") String retryCapable,
            @Value("${platform.kafka.retry.dlq-only-topics:}") String dlqOnly,
            @Value("${platform.kafka.retry.main-backoff-ms:500}") long backoff,
            @Value("${platform.kafka.retry.main-attempts:3}") long attempts) {
        var f = new ConcurrentKafkaListenerContainerFactory<Object, Object>();
        configurer.configure(f, cf);
        f.getContainerProperties().setObservationEnabled(true);
        f.setCommonErrorHandler(RetryDlqSupport.errorHandler(template, meters, csv(retryCapable), csv(dlqOnly), backoff, attempts));
        return f;
    }

    @Bean(name = "retryKafkaListenerContainerFactory")
    ConcurrentKafkaListenerContainerFactory<Object, Object> retryKafkaListenerContainerFactory(
            ConcurrentKafkaListenerContainerFactoryConfigurer configurer, ConsumerFactory<Object, Object> cf,
            KafkaTemplate<Object, Object> template, MeterRegistry meters,
            @Value("${platform.kafka.retry.retry-capable-topics:" + "order.paid,payment.failed,ledger.posted" + "}") String retryCapable,
            @Value("${platform.kafka.retry.dlq-only-topics:}") String dlqOnly,
            @Value("${platform.kafka.retry.retry-backoff-ms:2000}") long backoff,
            @Value("${platform.kafka.retry.retry-attempts:3}") long attempts,
            @Value("${platform.kafka.retry.retry-delay-ms:5000}") long delayMs) {
        var f = new ConcurrentKafkaListenerContainerFactory<Object, Object>();
        configurer.configure(f, cf);
        f.getContainerProperties().setObservationEnabled(true);
        f.setCommonErrorHandler(RetryDlqSupport.errorHandler(template, meters, csv(retryCapable), csv(dlqOnly), backoff, attempts));
        RecordInterceptor<Object, Object> delay = (rec, consumer) -> {
            long wait = Math.min(30_000, rec.timestamp() + delayMs - System.currentTimeMillis());
            if (wait > 0) {
                try {
                    Thread.sleep(wait);
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
            }
            return rec;
        };
        f.setRecordInterceptor(delay);
        return f;
    }
}
