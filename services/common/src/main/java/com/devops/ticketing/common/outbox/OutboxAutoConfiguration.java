package com.devops.ticketing.common.outbox;

import io.micrometer.core.instrument.MeterRegistry;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.AutoConfiguration;
import org.springframework.boot.autoconfigure.condition.ConditionalOnBean;
import org.springframework.boot.autoconfigure.condition.ConditionalOnClass;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.jdbc.autoconfigure.JdbcTemplateAutoConfiguration;
import org.springframework.boot.kafka.autoconfigure.KafkaAutoConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

/** Enabled with {@code platform.outbox.enabled=true}; the relay thread with {@code platform.outbox.relay.enabled=true} (default). */
@AutoConfiguration(after = {KafkaAutoConfiguration.class, JdbcTemplateAutoConfiguration.class,
        org.springframework.boot.jdbc.autoconfigure.DataSourceTransactionManagerAutoConfiguration.class})
@ConditionalOnClass({KafkaTemplate.class, JdbcTemplate.class})
@ConditionalOnProperty(name = "platform.outbox.enabled", havingValue = "true")
@EnableScheduling
public class OutboxAutoConfiguration {

    @Bean
    @ConditionalOnBean(JdbcTemplate.class)
    OutboxRepository outboxRepository(JdbcTemplate jdbc) {
        return new OutboxRepository(jdbc);
    }

    @Bean
    @ConditionalOnBean({JdbcTemplate.class, KafkaTemplate.class, PlatformTransactionManager.class})
    @ConditionalOnProperty(name = "platform.outbox.relay.enabled", havingValue = "true", matchIfMissing = true)
    OutboxRelay outboxRelay(JdbcTemplate jdbc, PlatformTransactionManager txm, KafkaTemplate<Object, Object> kafka,
                            MeterRegistry meters,
                            org.springframework.beans.factory.ObjectProvider<io.micrometer.tracing.Tracer> tracer,
                            @Value("${platform.outbox.relay.batch-size:100}") int batchSize,
                            @Value("${platform.outbox.relay.send-timeout-ms:10000}") long sendTimeoutMs) {
        io.micrometer.tracing.Tracer t = tracer.getIfAvailable();
        org.slf4j.LoggerFactory.getLogger(OutboxAutoConfiguration.class).info(
                "outbox trace restore: path={} javaagent={} micrometerTracerBean={}",
                com.devops.ticketing.common.trace.TraceRestore.path(t),
                com.devops.ticketing.common.trace.TraceRestore.agentAttached(), t != null);
        return new OutboxRelay(jdbc, new TransactionTemplate(txm), kafka, meters, batchSize, sendTimeoutMs, t);
    }
}
