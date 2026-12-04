package com.devops.ticketing.audit;

import static org.assertj.core.api.Assertions.assertThat;

import com.devops.ticketing.common.event.EventEnvelope;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import org.apache.kafka.clients.admin.AdminClient;
import org.apache.kafka.clients.admin.NewTopic;
import org.apache.kafka.clients.consumer.ConsumerConfig;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.apache.kafka.clients.consumer.KafkaConsumer;
import org.apache.kafka.clients.producer.KafkaProducer;
import org.apache.kafka.clients.producer.ProducerConfig;
import org.apache.kafka.clients.producer.ProducerRecord;
import org.apache.kafka.common.serialization.StringDeserializer;
import org.apache.kafka.common.serialization.StringSerializer;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.kafka.KafkaContainer;
import org.testcontainers.postgresql.PostgreSQLContainer;

/**
 * Real Kafka + PostgreSQL: idempotent audit insert, and the failure path order.paid -> order.paid.retry -> order.paid.dlq.
 * Needs Docker: ./gradlew :notification-audit-worker:integrationTest
 * Notification sends are forced to fail ({@code notification.simulate.failure-rate=1.0}) ONLY for order.paid, so
 * order.created (audited, no notification) keeps working in the same context.
 */
@Tag("integration")
@Testcontainers
@SpringBootTest(properties = {
        "notification.simulate.failure-rate=1.0",
        "platform.kafka.retry.main-backoff-ms=100",
        "platform.kafka.retry.main-attempts=2",
        "platform.kafka.retry.retry-backoff-ms=100",
        "platform.kafka.retry.retry-attempts=2",
        "platform.kafka.retry.retry-delay-ms=300",
        "spring.kafka.consumer.auto-offset-reset=earliest"})
class AuditPipelineIT {

    @Container
    static final KafkaContainer KAFKA = new KafkaContainer("apache/kafka:4.4.0");
    @Container
    static final PostgreSQLContainer PG = new PostgreSQLContainer("postgres:17.12-alpine");

    static {
        KAFKA.start();
        Properties p = new Properties();
        p.put("bootstrap.servers", KAFKA.getBootstrapServers());
        try (AdminClient admin = AdminClient.create(p)) {
            List<NewTopic> topics = new ArrayList<>();
            for (String t : List.of("order.created", "order.paid", "payment.failed", "inventory.released", "ledger.posted",
                    "order.paid.retry", "payment.failed.retry", "ledger.posted.retry",
                    "order.paid.dlq", "payment.failed.dlq", "ledger.posted.dlq")) {
                topics.add(new NewTopic(t, 1, (short) 1));
            }
            admin.createTopics(topics).all().get();
        } catch (Exception e) {
            throw new ExceptionInInitializerError(e);
        }
    }

    @DynamicPropertySource
    static void props(DynamicPropertyRegistry r) {
        r.add("spring.kafka.bootstrap-servers", KAFKA::getBootstrapServers);
        r.add("spring.datasource.url", PG::getJdbcUrl);
        r.add("spring.datasource.username", PG::getUsername);
        r.add("spring.datasource.password", PG::getPassword);
    }

    @Autowired AuditService audit;
    @Autowired JdbcTemplate jdbc;

    @Test
    void duplicateEventIsAuditedOnce() throws Exception {
        EventEnvelope e = EventEnvelope.of("OrderCreated", "order-1", null, Map.of("orderId", "order-1"));
        ExecutorService pool = Executors.newFixedThreadPool(16);
        CountDownLatch go = new CountDownLatch(1);
        List<Future<Boolean>> fs = new ArrayList<>();
        for (int i = 0; i < 16; i++) {
            fs.add(pool.submit(() -> {
                go.await();
                return audit.process("order.created", 0, 1, e);
            }));
        }
        go.countDown();
        int applied = 0;
        for (Future<Boolean> f : fs) if (f.get()) applied++;
        pool.shutdown();
        assertThat(applied).isEqualTo(1);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM audit_log WHERE event_id = ?", Integer.class, e.eventId())).isEqualTo(1);
    }

    @Test
    void failingNotificationIsRetriedThenLandsInDlq() {
        String orderId = "order-dlq-" + UUID.randomUUID();
        EventEnvelope e = EventEnvelope.of("OrderPaid", orderId, null, Map.of("orderId", orderId, "userId", "u1", "amount", 100));

        Properties pp = new Properties();
        pp.put(ProducerConfig.BOOTSTRAP_SERVERS_CONFIG, KAFKA.getBootstrapServers());
        pp.put(ProducerConfig.KEY_SERIALIZER_CLASS_CONFIG, StringSerializer.class.getName());
        pp.put(ProducerConfig.VALUE_SERIALIZER_CLASS_CONFIG, StringSerializer.class.getName());
        try (var producer = new KafkaProducer<String, String>(pp)) {
            producer.send(new ProducerRecord<>("order.paid", orderId, e.toJson()));
            producer.flush();
        }

        Properties cp = new Properties();
        cp.put(ConsumerConfig.BOOTSTRAP_SERVERS_CONFIG, KAFKA.getBootstrapServers());
        cp.put(ConsumerConfig.GROUP_ID_CONFIG, "test-dlq-reader-" + UUID.randomUUID());
        cp.put(ConsumerConfig.AUTO_OFFSET_RESET_CONFIG, "earliest");
        cp.put(ConsumerConfig.KEY_DESERIALIZER_CLASS_CONFIG, StringDeserializer.class.getName());
        cp.put(ConsumerConfig.VALUE_DESERIALIZER_CLASS_CONFIG, StringDeserializer.class.getName());
        ConsumerRecord<String, String> dead = null;
        try (var consumer = new KafkaConsumer<String, String>(cp)) {
            consumer.subscribe(List.of("order.paid.dlq"));
            long deadline = System.currentTimeMillis() + 60_000;
            while (dead == null && System.currentTimeMillis() < deadline) {
                for (var r : consumer.poll(Duration.ofMillis(500))) {
                    if (orderId.equals(r.key())) dead = r;
                }
            }
        }
        assertThat(dead).as("record routed to order.paid.dlq").isNotNull();
        assertThat(EventEnvelope.fromJson(dead.value()).eventId()).isEqualTo(e.eventId());
        assertThat(jdbc.queryForObject("SELECT count(*) FROM audit_log WHERE event_id = ?", Integer.class, e.eventId()))
                .as("failed TX rolled back, nothing half-written").isZero();
    }
}
