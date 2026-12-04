package com.devops.ticketing.audit;

import java.util.concurrent.ThreadLocalRandom;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * *** SIMULATION *** No real e-mail/SMS/push provider is called; the "send" is a log line.
 * {@code notification.simulate.failure-rate} makes a fraction of sends throw, to exercise retry -> DLQ routing.
 */
@Component
public class NotificationSender {
    private static final Logger log = LoggerFactory.getLogger(NotificationSender.class);
    private final double failureRate;

    public NotificationSender(@Value("${notification.simulate.failure-rate:0.0}") double failureRate) {
        this.failureRate = failureRate;
    }

    public void send(String recipient, String subject) {
        if (failureRate > 0 && ThreadLocalRandom.current().nextDouble() < failureRate) {
            throw new IllegalStateException("simulated notification provider failure");
        }
        log.info("[SIMULATED NOTIFICATION] to={} subject={}", recipient, subject);
    }
}
