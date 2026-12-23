package com.devops.ticketing.order;

import static org.assertj.core.api.Assertions.assertThat;

import com.devops.ticketing.order.InventoryClient.HoldLostReason;
import org.junit.jupiter.api.Test;

/** TS-110: the order failure reason says WHY the hold was lost (it used to be one RESERVATION_EXPIRED bucket). */
class InventoryClientClassifyTest {
    @Test
    void mapsInventoryErrorCodesToDistinctReasons() {
        assertThat(InventoryClient.classify(409, "{\"code\":\"CAPACITY_EXCEEDED\"}")).isEqualTo(HoldLostReason.CAPACITY_EXCEEDED);
        assertThat(InventoryClient.classify(409, "{\"code\":\"RESERVATION_EXPIRED\"}")).isEqualTo(HoldLostReason.EXPIRED);
        assertThat(InventoryClient.classify(409, "{\"code\":\"RESERVATION_NOT_ACTIVE\"}")).isEqualTo(HoldLostReason.NOT_ACTIVE);
        assertThat(InventoryClient.classify(404, "{\"code\":\"RESERVATION_NOT_FOUND\"}")).isEqualTo(HoldLostReason.NOT_FOUND);
    }

    @Test
    void unknownBodiesFallBackByHttpStatus() {
        assertThat(InventoryClient.classify(404, null)).isEqualTo(HoldLostReason.NOT_FOUND);
        assertThat(InventoryClient.classify(409, "")).isEqualTo(HoldLostReason.NOT_ACTIVE);
    }

    @Test
    void failureReasonsAreStableStrings() {
        assertThat(HoldLostReason.EXPIRED.failureReason()).isEqualTo("RESERVATION_EXPIRED");
        assertThat(HoldLostReason.NOT_FOUND.failureReason()).isEqualTo("RESERVATION_NOT_FOUND");
        assertThat(HoldLostReason.NOT_ACTIVE.failureReason()).isEqualTo("RESERVATION_NOT_ACTIVE");
        assertThat(HoldLostReason.CAPACITY_EXCEEDED.failureReason()).isEqualTo("INVENTORY_CAPACITY_EXCEEDED");
    }

    /** Same literal in inventory-lock-service (ReservationIdTest): both sides must derive the same hold id. */
    @Test
    void reservationIdMatchesTheInventoryService() {
        org.assertj.core.api.Assertions.assertThat(InventoryClient.reservationIdFor("order-1", "evt-1001", "VIP"))
                .isEqualTo("666d420b-7659-35e8-80e7-11468895491e");
    }
}
