package com.devops.ticketing.common.outbox;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import com.devops.ticketing.common.event.EventEnvelope;
import java.io.File;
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
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.kafka.KafkaContainer;
import org.testcontainers.postgresql.PostgreSQLContainer;

/**
 * TS-068/TS-111: the relay running as a real {@code @Scheduled} bean under the REAL OpenTelemetry javaagent must publish
 * with the ORIGINAL request trace, and the agent's own producer span must be its child, not a child of the agent's
 * {@code OutboxRelay.poll} span. Skipped (never faked) unless OTEL_AGENT_JAR points at the agent jar:
 *   OTEL_AGENT_JAR=/path/opentelemetry-javaagent.jar ./gradlew :common:integrationTest
 */
@Tag("integration")
@Testcontainers
class OutboxRelayJavaagentIT {
    static final String TP = "00-4bf724c82047440571613fb0bdc5cfa6-1924e2808faaaac5-01";
    @Container static final KafkaContainer KAFKA = new KafkaContainer("apache/kafka:4.4.0");
    @Container static final PostgreSQLContainer PG = new PostgreSQLContainer("postgres:17.12-alpine");

    static JdbcTemplate jdbc;

    @BeforeAll
    static void setup() throws Exception {
        jdbc = new JdbcTemplate(new DriverManagerDataSource(PG.getJdbcUrl(), PG.getUsername(), PG.getPassword()));
        jdbc.execute("CREATE TABLE outbox (id BIGSERIAL PRIMARY KEY, event_id UUID NOT NULL UNIQUE, topic VARCHAR(128) NOT NULL, "
                + "aggregate_id VARCHAR(128) NOT NULL, payload TEXT NOT NULL, traceparent VARCHAR(64), "
                + "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), sent_at TIMESTAMPTZ)");
        Properties p = new Properties();
        p.put("bootstrap.servers", KAFKA.getBootstrapServers());
        try (AdminClient admin = AdminClient.create(p)) {
            admin.createTopics(List.of(new NewTopic("order.paid", 1, (short) 1))).all().get();
        }
    }

    private String run(String withTracer, String orderId) throws Exception {
        String jar = System.getenv("OTEL_AGENT_JAR");
        assumeTrue(jar != null && new File(jar).isFile(), "OTEL_AGENT_JAR not set");
        new OutboxRepository(jdbc).save("order.paid", EventEnvelope.of("OrderPaid", orderId, TP, Map.of("orderId", orderId)));
        ProcessBuilder pb = new ProcessBuilder(System.getProperty("java.home") + "/bin/java", "-javaagent:" + jar,
                "-Dotel.traces.exporter=logging", "-Dotel.metrics.exporter=none", "-Dotel.logs.exporter=none",
                "-Dotel.bsp.schedule.delay=200", "-Dotel.instrumentation.common.default-enabled=true",
                "-cp", System.getProperty("java.class.path"), RelayAgentMain.class.getName(),
                PG.getJdbcUrl(), PG.getUsername(), PG.getPassword(), KAFKA.getBootstrapServers(), withTracer);
        pb.redirectErrorStream(true);
        Process p = pb.start();
        String out = new String(p.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
        assertThat(p.waitFor()).as(out).isZero();
        return out;
    }

    private ConsumerRecord<String, String> consume(String key) {
        Properties c = new Properties();
        c.put("bootstrap.servers", KAFKA.getBootstrapServers());
        c.put("group.id", "it-" + UUID.randomUUID());
        c.put("auto.offset.reset", "earliest");
        c.put("key.deserializer", "org.apache.kafka.common.serialization.StringDeserializer");
        c.put("value.deserializer", "org.apache.kafka.common.serialization.StringDeserializer");
        try (KafkaConsumer<String, String> consumer = new KafkaConsumer<>(c)) {
            consumer.subscribe(List.of("order.paid"));
            long end = System.currentTimeMillis() + 20_000;
            while (System.currentTimeMillis() < end) {
                for (ConsumerRecord<String, String> r : consumer.poll(Duration.ofMillis(500))) {
                    if (key.equals(r.key())) return r;
                }
            }
        }
        throw new AssertionError("no record for key " + key);
    }

    private void assertRestored(String withTracer) throws Exception {
        String orderId = UUID.randomUUID().toString();
        String out = run(withTracer, orderId);
        var h = consume(orderId).headers().lastHeader("traceparent");
        assertThat(h).as("traceparent header\n" + out).isNotNull();
        assertThat(new String(h.value(), StandardCharsets.UTF_8)).as(out).startsWith("00-4bf724c82047440571613fb0bdc5cfa6-");
        // the agent's "order.paid publish" span must belong to the request trace
        assertThat(out.lines().filter(l -> l.contains("order.paid publish")).findFirst().orElse(""))
                .as(out).contains("4bf724c82047440571613fb0bdc5cfa6");
    }

    @Test
    void withAMicrometerTracerBeanPresent() throws Exception { assertRestored("true"); }

    @Test
    void withoutAMicrometerTracerBean() throws Exception { assertRestored("false"); }
}
