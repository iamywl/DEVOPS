package com.devops.ticketing.order;

import static org.assertj.core.api.Assertions.assertThat;

import java.math.BigDecimal;
import org.junit.jupiter.api.Test;

class OrderRequestTest {
    private static OrderRequest req(String sku, int qty, String amount) {
        return new OrderRequest("evt-1001", sku, qty, new BigDecimal(amount), null, "user-1");
    }

    @Test
    void numericFormattingDoesNotChangeTheHash() {
        assertThat(req("VIP", 2, "440000").hash()).isEqualTo(req("VIP", 2, "440000.00").hash());
        assertThat(new OrderRequest("evt-1001", "VIP", 2, new BigDecimal("440000"), "KRW", "user-1").hash())
                .as("explicit default currency == omitted currency").isEqualTo(req("VIP", 2, "440000").hash());
    }

    @Test
    void anyRealDifferenceChangesTheHash() {
        String base = req("VIP", 2, "440000").hash();
        assertThat(req("R", 2, "440000").hash()).isNotEqualTo(base);
        assertThat(req("VIP", 3, "440000").hash()).isNotEqualTo(base);
        assertThat(req("VIP", 2, "440001").hash()).isNotEqualTo(base);
        assertThat(new OrderRequest("evt-1002", "VIP", 2, new BigDecimal("440000"), null, "user-1").hash()).isNotEqualTo(base);
        assertThat(new OrderRequest("evt-1001", "VIP", 2, new BigDecimal("440000"), null, "user-2").hash()).isNotEqualTo(base);
    }

    @Test
    void hashIsSha256Hex() {
        assertThat(req("VIP", 1, "1").hash()).hasSize(64).matches("[0-9a-f]{64}");
    }

    @Test
    void orderIdIsDeterministicPerKey() {
        assertThat(OrderService.orderIdFor("key-1")).isEqualTo(OrderService.orderIdFor("key-1"));
        assertThat(OrderService.orderIdFor("key-1")).isNotEqualTo(OrderService.orderIdFor("key-2"));
    }
}
