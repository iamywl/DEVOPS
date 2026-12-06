package com.devops.ticketing.order;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.UUID;
import java.util.concurrent.CopyOnWriteArrayList;
import org.apache.kafka.clients.admin.AdminClient;
import org.apache.kafka.clients.admin.NewTopic;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.apache.kafka.clients.consumer.KafkaConsumer;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.kafka.KafkaContainer;
import org.testcontainers.postgresql.PostgreSQLContainer;

/**
 * TS-068 / TS-111, real application level: the actual {@link OrderApplication} (Boot 4 auto-configuration, Micrometer
 * observation around {@code @Scheduled}, Boot's own OTel SDK + ContextStorage wrapper, spring.kafka.template.observation-enabled
 * from platform-common.yml, MANAGEMENT_TRACING_ENABLED=false) runs in a forked JVM with the REAL OpenTelemetry javaagent
 * against real PostgreSQL and Kafka. A row whose traceparent belongs to an HTTP request must come out as a Kafka producer
 * span in THAT trace (not in a trace rooted at OutboxRelay.poll) and the record header must carry that trace id.
 * Skipped (never faked) unless OTEL_AGENT_JAR points at the agent jar (2.34.0 in the images). Optional SCOUTER_AGENT_JAR
 * attaches Scouter as well, as in the pods:
 *   OTEL_AGENT_JAR=... [SCOUTER_AGENT_JAR=...] ./gradlew :order-payment-service:integrationTest
 */
@Tag("integration")
@Testcontainers
class OutboxTraceUnderAgentIT {
    static final String TRACE_ID = "4bf724c82047440571613fb0bdc5cfa6";
    static final String TP = "00-" + TRACE_ID + "-1924e2808faaaac5-01";
    @Container static final KafkaContainer KAFKA = new KafkaContainer("apache/kafka:4.4.0");
    @Container static final PostgreSQLContainer PG = new PostgreSQLContainer("postgres:17.12-alpine");

    @Test
    void producerSpanJoinsTheTraceStoredInTheOutboxRow() throws Exception {
        String jar = System.getenv("OTEL_AGENT_JAR");
        assumeTrue(jar != null && new File(jar).isFile(), "OTEL_AGENT_JAR not set");
        Properties p = new Properties();
        p.put("bootstrap.servers", KAFKA.getBootstrapServers());
        try (AdminClient admin = AdminClient.create(p)) {
            admin.createTopics(List.of(new NewTopic("order.paid", 1, (short) 1))).all().get();
        }

        List<String> cmd = new java.util.ArrayList<>(List.of(System.getProperty("java.home") + "/bin/java", "-javaagent:" + jar));
        String scouter = System.getenv("SCOUTER_AGENT_JAR");
        if (scouter != null && new File(scouter).isFile()) {
            cmd.addAll(List.of("-javaagent:" + scouter, "-Dscouter.config=/tmp/it-scouter.conf", "-Dlog_dir=/tmp/it-scouter",
                    "-Dnet_collector_ip=127.0.0.1"));
        }
        cmd.addAll(List.of("-Dotel.traces.exporter=logging", "-Dotel.metrics.exporter=none", "-Dotel.logs.exporter=none",
                "-Dotel.bsp.schedule.delay=200", "-cp", System.getProperty("java.class.path"), OrderApplication.class.getName()));
        ProcessBuilder pb = new ProcessBuilder(cmd);
        pb.environment().putAll(Map.of(
                "DB_URL", PG.getJdbcUrl(), "DB_USERNAME", PG.getUsername(), "DB_PASSWORD", PG.getPassword(),
                "KAFKA_BOOTSTRAP_SERVERS", KAFKA.getBootstrapServers(), "SERVER_PORT", "0", "MANAGEMENT_SERVER_PORT", "0",
                "MANAGEMENT_TRACING_ENABLED", "false", "OTEL_SERVICE_NAME", "order-payment-service"));
        pb.redirectErrorStream(true);
        Process proc = pb.start();
        List<String> out = new CopyOnWriteArrayList<>();
        Thread reader = new Thread(() -> {
            try (var r = new BufferedReader(new InputStreamReader(proc.getInputStream(), StandardCharsets.UTF_8))) {
                for (String l; (l = r.readLine()) != null; ) out.add(l);
            } catch (Exception ignored) { }
        });
        reader.setDaemon(true);
        reader.start();
        try {
            JdbcTemplate jdbc = new JdbcTemplate(new DriverManagerDataSource(PG.getJdbcUrl(), PG.getUsername(), PG.getPassword()));
            String orderId = UUID.randomUUID().toString();
            long deadline = System.currentTimeMillis() + 90_000;
            boolean inserted = false;
            while (!inserted && System.currentTimeMillis() < deadline) {
                try { // the table exists once Flyway ran inside the forked app
                    jdbc.update("INSERT INTO outbox (event_id, topic, aggregate_id, payload, traceparent) VALUES (?, 'order.paid', ?, '{}', ?)",
                            UUID.randomUUID(), orderId, TP);
                    inserted = true;
                } catch (RuntimeException e) {
                    Thread.sleep(500);
                }
            }
            assertThat(inserted).as("outbox table never appeared\n" + String.join("\n", out)).isTrue();

            ConsumerRecord<String, String> rec = consume(orderId);
            var h = rec.headers().lastHeader("traceparent");
            assertThat(h).as("traceparent header\n" + String.join("\n", out)).isNotNull();
            assertThat(new String(h.value(), StandardCharsets.UTF_8)).startsWith("00-" + TRACE_ID + "-");
            Thread.sleep(2000); // agent batch flush
            String all = String.join("\n", out);
            String producerSpan = out.stream().filter(l -> l.contains("'order.paid publish'")).findFirst().orElse("");
            assertThat(producerSpan).as("agent producer span must be in the request trace, not in a new OutboxRelay.poll trace\n" + all)
                    .contains(TRACE_ID);
            assertThat(all).contains("outbox trace restore: path=otel-api-via-javaagent");
        } finally {
            proc.destroy();
            proc.waitFor();
        }
    }

    private static ConsumerRecord<String, String> consume(String key) {
        Properties c = new Properties();
        c.put("bootstrap.servers", KAFKA.getBootstrapServers());
        c.put("group.id", "it-" + UUID.randomUUID());
        c.put("auto.offset.reset", "earliest");
        c.put("key.deserializer", "org.apache.kafka.common.serialization.StringDeserializer");
        c.put("value.deserializer", "org.apache.kafka.common.serialization.StringDeserializer");
        try (KafkaConsumer<String, String> consumer = new KafkaConsumer<>(c)) {
            consumer.subscribe(List.of("order.paid"));
            long end = System.currentTimeMillis() + 60_000;
            while (System.currentTimeMillis() < end) {
                for (ConsumerRecord<String, String> r : consumer.poll(Duration.ofMillis(500))) {
                    if (key.equals(r.key())) return r;
                }
            }
        }
        throw new AssertionError("no record for key " + key);
    }
}
