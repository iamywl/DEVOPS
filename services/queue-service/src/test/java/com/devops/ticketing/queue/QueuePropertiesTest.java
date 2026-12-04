package com.devops.ticketing.queue;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Duration;
import org.junit.jupiter.api.Test;

class QueuePropertiesTest {
    private static QueueProperties props(int rate, long intervalMs) {
        return new QueueProperties(rate, intervalMs, Duration.ofMinutes(5), "x".repeat(32));
    }

    @Test
    void admitPerTickScalesWithInterval() {
        assertThat(props(50, 1000).admitPerTick()).isEqualTo(50);
        assertThat(props(50, 500).admitPerTick()).isEqualTo(25);
        assertThat(props(1, 100).admitPerTick()).isEqualTo(1); // never zero
    }
}
