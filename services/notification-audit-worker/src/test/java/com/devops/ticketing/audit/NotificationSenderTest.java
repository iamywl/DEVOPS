package com.devops.ticketing.audit;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;

class NotificationSenderTest {
    @Test
    void failureRateZeroNeverThrows() {
        var s = new NotificationSender(0.0);
        for (int i = 0; i < 100; i++) assertThatCode(() -> s.send("u", "hello")).doesNotThrowAnyException();
    }

    @Test
    void failureRateOneAlwaysThrows() {
        var s = new NotificationSender(1.0);
        assertThatThrownBy(() -> s.send("u", "hello")).isInstanceOf(IllegalStateException.class);
        assertThat(true).isTrue();
    }
}
