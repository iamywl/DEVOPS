package com.devops.ticketing.common.outbox;

import static org.assertj.core.api.Assertions.assertThat;

import com.devops.ticketing.common.event.EventEnvelope;
import com.devops.ticketing.common.trace.TraceRestore;
import com.devops.ticketing.common.trace.Traceparents;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import io.micrometer.observation.ObservationHandler;
import io.micrometer.observation.ObservationRegistry;
import io.micrometer.tracing.Tracer;
import io.micrometer.tracing.handler.DefaultTracingObservationHandler;
import io.micrometer.tracing.handler.PropagatingSenderTracingObservationHandler;
import io.micrometer.tracing.otel.bridge.OtelCurrentTraceContext;
import io.micrometer.tracing.otel.bridge.OtelPropagator;
import io.micrometer.tracing.otel.bridge.OtelTracer;
import io.opentelemetry.api.trace.propagation.W3CTraceContextPropagator;
import io.opentelemetry.context.propagation.ContextPropagators;
import io.opentelemetry.sdk.OpenTelemetrySdk;
import io.opentelemetry.sdk.trace.SdkTracerProvider;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.UUID;
import org.apache.kafka.clients.admin.AdminClient;
import org.apache.kafka.clients.admin.NewTopic;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.apache.kafka.clients.consumer.KafkaConsumer;
import org.apache.kafka.common.header.Header;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.context.annotation.AnnotationConfigApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.kafka.core.DefaultKafkaProducerFactory;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.kafka.KafkaContainer;
import org.testcontainers.postgresql.PostgreSQLContainer;

/**
 * TS-042: the trace id stored in the outbox row must reach the Kafka record header even though the relay runs on a
 * scheduler thread with no current span. Real Kafka, real PostgreSQL, real Micrometer(OTel bridge) tracer and the real
 * KafkaTemplate observation that injects the header. Needs Docker: ./gradlew :common:integrationTest
 */
@Tag("integration")
@Testcontainers
class OutboxTraceContinuityIT {
    @Container static final KafkaContainer KAFKA = new KafkaContainer("apache/kafka:4.4.0");
    @Container static final PostgreSQLContainer PG = new PostgreSQLContainer("postgres:17.12-alpine");

    static JdbcTemplate jdbc;
    static TransactionTemplate tx;

    @BeforeAll
    static void setup() throws Exception {
        var ds = new DriverManagerDataSource(PG.getJdbcUrl(), PG.getUsername(), PG.getPassword());
        jdbc = new JdbcTemplate(ds);
        tx = new TransactionTemplate(new DataSourceTransactionManager(ds));
        jdbc.execute("CREATE TABLE outbox (id BIGSERIAL PRIMARY KEY, event_id UUID NOT NULL UNIQUE, topic VARCHAR(128) NOT NULL, "
                + "aggregate_id VARCHAR(128) NOT NULL, payload TEXT NOT NULL, traceparent VARCHAR(64), "
                + "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), sent_at TIMESTAMPTZ)");
        Properties p = new Properties();
        p.put("bootstrap.servers", KAFKA.getBootstrapServers());
        try (AdminClient admin = AdminClient.create(p)) {
            admin.createTopics(List.of(new NewTopic("order.paid", 1, (short) 1), new NewTopic("order.created", 1, (short) 1))).all().get();
        }
    }

    private static Tracer newTracer() {
        SdkTracerProvider tp = SdkTracerProvider.builder().build();
        OpenTelemetrySdk otel = OpenTelemetrySdk.builder().setTracerProvider(tp)
                .setPropagators(ContextPropagators.create(W3CTraceContextPropagator.getInstance())).build();
        io.opentelemetry.api.trace.Tracer ot = otel.getTracer("test");
        OtelTracer tracer = new OtelTracer(ot, new OtelCurrentTraceContext(), event -> { });
        OtelPropagator propagator = new OtelPropagator(otel.getPropagators(), ot);
        registry = ObservationRegistry.create();
        registry.observationConfig().observationHandler(new ObservationHandler.FirstMatchingCompositeObservationHandler(
                new PropagatingSenderTracingObservationHandler<>(tracer, propagator),
                new DefaultTracingObservationHandler(tracer)));
        return tracer;
    }

    static ObservationRegistry registry;

    private static String header(ConsumerRecord<String, String> rec, String name) {
        Header h = rec.headers().lastHeader(name);
        return h == null ? null : new String(h.value(), StandardCharsets.UTF_8);
    }

    private ConsumerRecord<String, String> consume(String topic, String key) {
        Properties c = new Properties();
        c.put("bootstrap.servers", KAFKA.getBootstrapServers());
        c.put("group.id", "it-" + UUID.randomUUID());
        c.put("auto.offset.reset", "earliest");
        c.put("key.deserializer", "org.apache.kafka.common.serialization.StringDeserializer");
        c.put("value.deserializer", "org.apache.kafka.common.serialization.StringDeserializer");
        try (KafkaConsumer<String, String> consumer = new KafkaConsumer<>(c)) {
            consumer.subscribe(List.of(topic));
            long end = System.currentTimeMillis() + 20_000;
            while (System.currentTimeMillis() < end) {
                for (ConsumerRecord<String, String> r : consumer.poll(Duration.ofMillis(500))) {
                    if (key.equals(r.key())) return r;
                }
            }
        }
        throw new AssertionError("no record for key " + key);
    }

    @Test
    void relayRestoresTheRequestTraceSoTheKafkaHeaderCarriesTheOriginalTraceId() {
        Tracer tracer = newTracer();
        // 1) the "request": a span exists while the outbox row is written, then the request thread is gone
        String traceparent;
        var requestSpan = tracer.nextSpan().name("POST /orders").start();
        try (var in = tracer.withSpan(requestSpan)) {
            traceparent = Traceparents.current(tracer);
        } finally {
            requestSpan.end();
        }
        String originalTraceId = Traceparents.traceId(traceparent);
        assertThat(originalTraceId).hasSize(32);
        String orderId = UUID.randomUUID().toString();
        new OutboxRepository(jdbc).save("order.paid", EventEnvelope.of("OrderPaid", orderId, traceparent, Map.of("orderId", orderId)));

        // 2) the relay, on a thread with NO current span (the scheduler)
        assertThat(tracer.currentSpan()).isNull();
        try (var ctx = new AnnotationConfigApplicationContext()) {
            var pf = new DefaultKafkaProducerFactory<Object, Object>(Map.<String, Object>of(
                    "bootstrap.servers", KAFKA.getBootstrapServers(),
                    "key.serializer", "org.apache.kafka.common.serialization.StringSerializer",
                    "value.serializer", "org.apache.kafka.common.serialization.StringSerializer"));
            ctx.registerBean(ObservationRegistry.class, () -> registry);
            ctx.registerBean("kafkaTemplate", KafkaTemplate.class, () -> {
                var t = new KafkaTemplate<Object, Object>(pf);
                t.setObservationEnabled(true);
                return t;
            });
            ctx.refresh();
            @SuppressWarnings("unchecked")
            KafkaTemplate<Object, Object> kafka = ctx.getBean(KafkaTemplate.class);
            int sent = new OutboxRelay(jdbc, tx, kafka, new SimpleMeterRegistry(), 10, 10_000, tracer).relayBatch();
            assertThat(sent).isEqualTo(1);
        }

        // 3) what a consumer would see
        ConsumerRecord<String, String> rec = consume("order.paid", orderId);
        String header = header(rec, "traceparent");
        assertThat(header).as("W3C traceparent header injected by the producer").isNotNull();
        assertThat(Traceparents.traceId(header)).as("same trace id as the originating request").isEqualTo(originalTraceId);
        assertThat(header(rec, "x-origin-traceparent")).isEqualTo(traceparent);
    }

    @Test
    void withoutAnyTracerTheStoredTraceparentIsStillPutOnTheRecord() {
        String tp = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01";
        String orderId = UUID.randomUUID().toString();
        new OutboxRepository(jdbc).save("order.created", EventEnvelope.of("OrderCreated", orderId, tp, Map.of("orderId", orderId)));
        var pf = new DefaultKafkaProducerFactory<Object, Object>(Map.<String, Object>of(
                "bootstrap.servers", KAFKA.getBootstrapServers(),
                "key.serializer", "org.apache.kafka.common.serialization.StringSerializer",
                "value.serializer", "org.apache.kafka.common.serialization.StringSerializer"));
        int sent = new OutboxRelay(jdbc, tx, new KafkaTemplate<>(pf), new SimpleMeterRegistry(), 10, 10_000, null).relayBatch();
        assertThat(sent).isEqualTo(1);
        assertThat(header(consume("order.created", orderId), "traceparent")).isEqualTo(tp);
    }
}
