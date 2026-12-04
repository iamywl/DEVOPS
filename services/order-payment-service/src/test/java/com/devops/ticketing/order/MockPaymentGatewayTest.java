package com.devops.ticketing.order;

import static org.assertj.core.api.Assertions.assertThat;

import java.math.BigDecimal;
import org.junit.jupiter.api.Test;

class MockPaymentGatewayTest {
    @Test
    void failureRateOneAlwaysDeclinesAndZeroNeverDoes() {
        var alwaysFail = new MockPaymentGateway(1.0, 0, 0);
        var neverFail = new MockPaymentGateway(0.0, 0, 0);
        for (int i = 0; i < 50; i++) {
            assertThat(alwaysFail.charge("o" + i, BigDecimal.TEN).success()).isFalse();
            assertThat(neverFail.charge("o" + i, BigDecimal.TEN).success()).isTrue();
        }
    }

    @Test
    void chargingTheSameOrderTwiceReturnsTheFirstOutcome() {
        var gw = new MockPaymentGateway(0.0, 0, 0);
        var first = gw.charge("order-1", BigDecimal.TEN);
        var second = gw.charge("order-1", BigDecimal.TEN);
        assertThat(second.gatewayRef()).isEqualTo(first.gatewayRef());
        assertThat(gw.chargeCount()).isEqualTo(1);
    }
}
