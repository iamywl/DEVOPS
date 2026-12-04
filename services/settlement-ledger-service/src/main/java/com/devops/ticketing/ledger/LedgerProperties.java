package com.devops.ticketing.ledger;

import java.math.BigDecimal;
import java.time.ZoneId;
import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "ledger")
public record LedgerProperties(BigDecimal feeRate, ZoneId businessZone, int partitionsAhead, String reconcileCron) {}
