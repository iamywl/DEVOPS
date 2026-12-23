package com.devops.ticketing.common.outbox;

import com.devops.ticketing.common.trace.TraceRestore;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import org.apache.kafka.clients.producer.ProducerRecord;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.kafka.support.SendResult;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.transaction.support.TransactionTemplate;
import java.util.concurrent.CompletableFuture;

/**
 * Polling outbox relay. Each poll runs in ONE transaction:
 * {@code SELECT ... WHERE sent_at IS NULL ORDER BY id LIMIT n FOR UPDATE SKIP LOCKED} -> send to Kafka
 * (idempotent producer, acks=all) -> wait for broker acks in order -> mark the acked prefix as sent.
 * SKIP LOCKED lets several instances relay disjoint batches without blocking; a crash between ack and
 * commit re-sends (at-least-once) which consumers absorb through eventId de-duplication.
 * The first failed send stops marking, but later records of the batch may already be in Kafka: ordering is NOT guaranteed
 * across a failure. Today each order emits at most one event per topic, so nothing depends on it.
 */
public class OutboxRelay {
    private static final Logger log = LoggerFactory.getLogger(OutboxRelay.class);

    private record Row(long id, UUID eventId, String topic, String aggregateId, String payload, String traceparent) {}

    private final JdbcTemplate jdbc;
    private final TransactionTemplate tx;
    private final KafkaTemplate<Object, Object> kafka;
    private final int batchSize;
    private final long sendTimeoutMs;
    private final Counter published;
    private final Counter failed;
    private final io.micrometer.tracing.Tracer tracer;

    public OutboxRelay(JdbcTemplate jdbc, TransactionTemplate tx, KafkaTemplate<Object, Object> kafka,
                       MeterRegistry meters, int batchSize, long sendTimeoutMs) {
        this(jdbc, tx, kafka, meters, batchSize, sendTimeoutMs, null);
    }

    /** @param tracer Micrometer tracer or null (javaagent-only tracing); used to restore each row's original trace (TS-042) */
    public OutboxRelay(JdbcTemplate jdbc, TransactionTemplate tx, KafkaTemplate<Object, Object> kafka,
                       MeterRegistry meters, int batchSize, long sendTimeoutMs, io.micrometer.tracing.Tracer tracer) {
        this.tracer = tracer;
        this.jdbc = jdbc;
        this.tx = tx;
        this.kafka = kafka;
        this.batchSize = batchSize;
        this.sendTimeoutMs = sendTimeoutMs;
        this.published = Counter.builder("outbox.published").description("outbox rows published to Kafka").register(meters);
        this.failed = Counter.builder("outbox.publish.failures").description("outbox publish failures").register(meters);
        io.micrometer.core.instrument.Gauge.builder("outbox.pending", this, OutboxRelay::pendingCount)
                .description("unsent outbox rows").register(meters);
    }

    long pendingCount() {
        try {
            Long n = jdbc.queryForObject("SELECT count(*) FROM outbox WHERE sent_at IS NULL", Long.class);
            return n == null ? 0 : n;
        } catch (RuntimeException e) {
            return -1;
        }
    }

    @Scheduled(fixedDelayString = "${platform.outbox.relay.poll-interval-ms:200}")
    public void poll() {
        int n;
        do {
            try {
                Integer done = tx.execute(status -> relayBatch());
                n = done == null ? 0 : done;
            } catch (RuntimeException e) {
                failed.increment();
                log.warn("outbox relay batch failed, will retry: {}", e.toString());
                return;
            }
        } while (n >= batchSize);
    }

    /** Package-visible for tests. @return number of rows marked as sent */
    int relayBatch() {
        List<Row> rows = jdbc.query(
                "SELECT id, event_id, topic, aggregate_id, payload, traceparent FROM outbox "
                        + "WHERE sent_at IS NULL ORDER BY id LIMIT ? FOR UPDATE SKIP LOCKED",
                (rs, i) -> new Row(rs.getLong(1), rs.getObject(2, UUID.class), rs.getString(3), rs.getString(4),
                        rs.getString(5), rs.getString(6)),
                batchSize);
        if (rows.isEmpty()) return 0;

        List<CompletableFuture<SendResult<Object, Object>>> futures = new ArrayList<>(rows.size());
        for (Row r : rows) {
            ProducerRecord<Object, Object> rec = new ProducerRecord<>(r.topic(), r.aggregateId(), r.payload());
            rec.headers().add("eventId", r.eventId().toString().getBytes(StandardCharsets.UTF_8));
            if (r.traceparent() != null) {
                rec.headers().add("x-origin-traceparent", r.traceparent().getBytes(StandardCharsets.UTF_8));
                // Fallback for a producer with no tracing stack at all; a tracing stack overwrites it with the same trace id.
                if (tracer == null && TraceRestore.Parent.parse(r.traceparent()) != null) {
                    rec.headers().add("traceparent", r.traceparent().getBytes(StandardCharsets.UTF_8));
                }
            }
            // Producer span = child of the ORIGINAL request span, so the Kafka header carries the request's trace id.
            try (TraceRestore.Scope ignored = TraceRestore.open(tracer, r.traceparent(), "outbox publish " + r.topic())) {
                futures.add(kafka.send(rec));
            }
        }
        List<Long> acked = new ArrayList<>(rows.size());
        for (int i = 0; i < rows.size(); i++) {
            try {
                futures.get(i).get(sendTimeoutMs, TimeUnit.MILLISECONDS);
                acked.add(rows.get(i).id());
            } catch (Exception e) {
                if (e instanceof InterruptedException) Thread.currentThread().interrupt();
                failed.increment();
                log.warn("outbox publish failed id={} topic={}: {}", rows.get(i).id(), rows.get(i).topic(), e.toString());
                break; // keep ordering: do not mark anything after the first failure
            }
        }
        if (!acked.isEmpty()) {
            // TS-135: one statement, and its commit does not wait for the replica. Losing the mark in a failover only
            // re-sends the batch, which this relay already allows (at-least-once) and consumers absorb by eventId.
            jdbc.update(con -> {
                var ps = con.prepareStatement("WITH s AS MATERIALIZED (SELECT set_config('synchronous_commit', 'off', true)) "
                        + "UPDATE outbox SET sent_at = now() FROM s WHERE id = ANY (?)");
                ps.setArray(1, con.createArrayOf("bigint", acked.toArray()));
                return ps;
            });
        }
        published.increment(acked.size());
        return acked.size() == rows.size() ? acked.size() : 0; // partial -> stop looping, wait for next tick
    }
}
