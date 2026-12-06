package com.devops.ticketing.common.kafka;

import com.devops.ticketing.common.trace.TraceRestore;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.config.BeanPostProcessor;
import org.springframework.boot.autoconfigure.AutoConfiguration;
import org.springframework.boot.autoconfigure.condition.ConditionalOnClass;
import org.springframework.boot.kafka.autoconfigure.KafkaAutoConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.kafka.core.KafkaTemplate;

/**
 * TS-111. With the OpenTelemetry javaagent attached the agent instruments {@code KafkaProducer.send} itself. Spring
 * Kafka's own template observation ({@code spring.kafka.template.observation-enabled=true}, needed when there is no
 * agent) opens a Micrometer observation around every send, and on Boot 4 that replaced the context the agent reads:
 * the agent's {@code <topic> publish} span lost its parent and started a new trace (measured: restored outbox trace
 * 4bf724c8... vs producer span in an unrelated trace; with the template observation off the same span joined 4bf724c8...).
 * So when the agent is attached the template observation is switched off and the agent alone owns producer tracing.
 */
@AutoConfiguration(after = KafkaAutoConfiguration.class)
@ConditionalOnClass(KafkaTemplate.class)
public class AgentKafkaTracingAutoConfiguration {
    private static final Logger log = LoggerFactory.getLogger(AgentKafkaTracingAutoConfiguration.class);

    @Bean
    static BeanPostProcessor agentKafkaTemplateObservationOff() {
        return new BeanPostProcessor() {
            @Override
            public Object postProcessBeforeInitialization(Object bean, String beanName) {
                if (bean instanceof KafkaTemplate<?, ?> t && TraceRestore.agentAttached()) {
                    t.setObservationEnabled(false);
                    log.info("OpenTelemetry javaagent attached: KafkaTemplate '{}' Micrometer observation disabled, the agent traces producer sends", beanName);
                }
                return bean;
            }
        };
    }
}
