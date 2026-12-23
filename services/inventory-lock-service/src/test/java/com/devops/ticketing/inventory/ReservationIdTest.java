package com.devops.ticketing.inventory;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

class ReservationIdTest {
    /** Same literal in order-payment-service (InventoryClientClassifyTest): a refund names the hold by this id. */
    @Test
    void derivationIsSharedWithTheOrderService() {
        assertThat(ReservationService.reservationId("order-1", "evt-1001", "VIP")).isEqualTo("666d420b-7659-35e8-80e7-11468895491e");
    }
}
