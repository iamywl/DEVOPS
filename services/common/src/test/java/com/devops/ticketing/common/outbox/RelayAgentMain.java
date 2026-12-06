package com.devops.ticketing.common.outbox;

import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import io.micrometer.tracing.Tracer;
import io.micrometer.tracing.otel.bridge.OtelCurrentTraceContext;
import io.micrometer.tracing.otel.bridge.OtelTracer;
import io.opentelemetry.api.trace.propagation.W3CTraceContextPropagator;
import io.opentelemetry.context.propagation.ContextPropagators;
import io.opentelemetry.sdk.OpenTelemetrySdk;
import java.util.Map;
import org.springframework.context.annotation.AnnotationConfigApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.kafka.core.DefaultKafkaProducerFactory;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * Launched by OutboxRelayJavaagentIT in a JVM carrying the real OpenTelemetry javaagent. Same wiring as production:
 * the relay is a {@code @Scheduled} bean (the agent wraps {@code OutboxRelay.poll} in its own span), a Micrometer tracer
 * on the application's own OTel SDK exists (Boot 4 keeps it even with MANAGEMENT_TRACING_ENABLED=false) and the
 * KafkaTemplate has no observation, so only the agent instruments the Kafka producer.
 * args: jdbcUrl user password bootstrapServers [withTracer=true|false]
 */
public class RelayAgentMain {
    public static void main(String[] a) throws Exception {
        var ds = new DriverManagerDataSource(a[0], a[1], a[2]);
        JdbcTemplate jdbc = new JdbcTemplate(ds);
        TransactionTemplate tx = new TransactionTemplate(new DataSourceTransactionManager(ds));
        Tracer tracer = null;
        if (a.length < 5 || Boolean.parseBoolean(a[4])) {
            OpenTelemetrySdk otel = OpenTelemetrySdk.builder()
                    .setPropagators(ContextPropagators.create(W3CTraceContextPropagator.getInstance())).build();
            tracer = new OtelTracer(otel.getTracer("app"), new OtelCurrentTraceContext(), e -> { });
        }
        var pf = new DefaultKafkaProducerFactory<Object, Object>(Map.<String, Object>of(
                "bootstrap.servers", a[3],
                "key.serializer", "org.apache.kafka.common.serialization.StringSerializer",
                "value.serializer", "org.apache.kafka.common.serialization.StringSerializer"));
        final Tracer t = tracer;
        try (var ctx = new AnnotationConfigApplicationContext()) {
            ctx.register(Sched.class);
            ctx.registerBean(OutboxRelay.class, () -> new OutboxRelay(jdbc, tx, new KafkaTemplate<>(pf),
                    new SimpleMeterRegistry(), 10, 10_000, t));
            ctx.refresh();
            Thread.sleep(6000); // a few @Scheduled polls
        }
        Thread.sleep(3000); // let the agent's batch span processor flush
    }

    @org.springframework.context.annotation.Configuration
    @EnableScheduling
    static class Sched {}
}
