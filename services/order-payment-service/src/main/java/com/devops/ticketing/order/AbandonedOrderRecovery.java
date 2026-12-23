package com.devops.ticketing.order;

import com.fasterxml.jackson.databind.ObjectMapper;
import io.micrometer.core.instrument.MeterRegistry;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/**
 * Finds payments left open by a dead process and refunds them (known-limitations 4). A retry by the client is handled by
 * {@link OrderService#place}; this covers the client that never comes back. Every pod runs it: the idempotency key claim
 * decides who handles an order. The scan has no index on purpose - one would cost a write on every order.
 */
@Component
@ConditionalOnProperty(name = "orders.recovery.enabled", havingValue = "true", matchIfMissing = true)
public class AbandonedOrderRecovery {
    private static final Logger log = LoggerFactory.getLogger(AbandonedOrderRecovery.class);

    private record Open(long id, String key, String request) {}

    private final JdbcTemplate jdbc;
    private final OrderService orders;
    private final ObjectMapper mapper;
    private final OrderProperties props;
    private final MeterRegistry meters;

    public AbandonedOrderRecovery(JdbcTemplate jdbc, OrderService orders, ObjectMapper mapper, OrderProperties props, MeterRegistry meters) {
        this.jdbc = jdbc;
        this.orders = orders;
        this.mapper = mapper;
        this.props = props;
        this.meters = meters;
    }

    @Scheduled(fixedDelayString = "${orders.recovery.interval-ms:120000}", initialDelayString = "${orders.recovery.interval-ms:120000}")
    public void run() {
        List<Open> open;
        try {
            open = jdbc.query("SELECT id, idempotency_key, request FROM payments WHERE status IN ('INITIATED', 'REFUNDING') "
                            + "AND idempotency_key IS NOT NULL AND updated_at < now() - (? * interval '1 second') ORDER BY updated_at LIMIT ?",
                    (rs, i) -> new Open(rs.getLong(1), rs.getString(2), rs.getString(3)),
                    props.recovery().after().toSeconds(), props.recovery().batchSize());
        } catch (RuntimeException e) {
            log.warn("abandoned order scan failed: {}", e.toString());
            return;
        }
        for (Open p : open) {
            String result;
            try {
                result = orders.abandon(p.key(), mapper.readValue(p.request(), OrderRequest.class)).name().toLowerCase();
            } catch (Exception e) {
                result = "error";
                log.warn("abandoned order of payment {} not refunded yet: {}", p.id(), e.toString());
            }
            // anything still open goes to the back of the queue, so one bad row cannot block the others
            jdbc.update("UPDATE payments SET updated_at = now() WHERE id = ? AND status IN ('INITIATED', 'REFUNDING')", p.id());
            meters.counter("orders.abandoned", "result", result).increment();
        }
        if (!open.isEmpty()) log.info("abandoned order recovery handled {} open payment(s)", open.size());
    }
}
