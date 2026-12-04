package com.devops.ticketing.ledger;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.math.BigDecimal;
import java.util.Random;
import org.junit.jupiter.api.Test;

class JournalTest {
    private static final BigDecimal FEE = new BigDecimal("0.03");

    @Test
    void splitsRevenueAndFeeAndBalances() {
        Journal j = Journal.forPaidOrder("o-1", new BigDecimal("220000.00"), FEE);
        assertThat(j.debit()).isEqualByComparingTo("220000.00");
        assertThat(j.credit()).isEqualByComparingTo("220000.00");
        assertThat(j.lines()).extracting(Journal.Line::account).containsExactly("1100", "4000", "4100");
        assertThat(j.lines().get(2).amount()).isEqualByComparingTo("6600.00");
    }

    @Test
    void debitAlwaysEqualsCreditForArbitraryAmountsIncludingRoundingEdges() {
        Random rnd = new Random(1234);
        for (int i = 0; i < 20_000; i++) {
            BigDecimal amount = BigDecimal.valueOf(1 + rnd.nextInt(2_000_000_000), 2); // 0.01 .. 20,000,000.00
            Journal j = Journal.forPaidOrder("o-" + i, amount, FEE);
            assertThat(j.debit()).as("amount=%s", amount).isEqualByComparingTo(j.credit());
            assertThat(j.debit()).isEqualByComparingTo(amount);
        }
    }

    @Test
    void tinyAmountWithZeroFeeStillHasTwoBalancedLegs() {
        Journal j = Journal.forPaidOrder("o-tiny", new BigDecimal("0.10"), FEE); // fee rounds to 0.00
        assertThat(j.lines()).hasSize(2);
        assertThat(j.debit()).isEqualByComparingTo(j.credit());
    }

    @Test
    void rejectsNonPositiveAndSubCentAmounts() {
        assertThatThrownBy(() -> Journal.forPaidOrder("o", BigDecimal.ZERO, FEE)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> Journal.forPaidOrder("o", new BigDecimal("-5.00"), FEE)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> Journal.forPaidOrder("o", new BigDecimal("1.005"), FEE)).isInstanceOf(ArithmeticException.class);
    }

    @Test
    void assertBalancedCatchesTamperedLines() {
        Journal ok = Journal.forPaidOrder("o", new BigDecimal("100.00"), FEE);
        var broken = new Journal("o", ok.total(), java.util.List.of(ok.lines().get(0), ok.lines().get(1)));
        assertThatThrownBy(broken::assertBalanced).isInstanceOf(IllegalStateException.class);
    }
}
