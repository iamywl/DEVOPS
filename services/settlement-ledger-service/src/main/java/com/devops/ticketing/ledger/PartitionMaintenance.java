package com.devops.ticketing.ledger;

import java.time.LocalDate;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/** Keeps {@code partitions-ahead} future monthly partitions of ledger_posting available (idempotent SQL function). */
@Component
public class PartitionMaintenance {
    private static final Logger log = LoggerFactory.getLogger(PartitionMaintenance.class);
    private final JdbcTemplate jdbc;
    private final LedgerProperties props;

    public PartitionMaintenance(JdbcTemplate jdbc, LedgerProperties props) {
        this.jdbc = jdbc;
        this.props = props;
    }

    @EventListener(ApplicationReadyEvent.class)
    @Scheduled(cron = "0 5 2 * * *")
    public void ensureFuturePartitions() {
        LocalDate today = LocalDate.now(props.businessZone());
        for (int i = 0; i <= props.partitionsAhead(); i++) {
            String part = jdbc.queryForObject("SELECT ensure_ledger_partition(?)", String.class, today.plusMonths(i));
            log.debug("partition ready: {}", part);
        }
    }
}
