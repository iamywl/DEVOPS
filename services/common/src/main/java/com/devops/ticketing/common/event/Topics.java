package com.devops.ticketing.common.event;

import java.util.Set;

/** Kafka topic names — authoritative list is docs/platform-contract.md section 5. */
public final class Topics {
    public static final String ORDER_CREATED = "order.created";
    public static final String ORDER_PAID = "order.paid";
    public static final String PAYMENT_FAILED = "payment.failed";
    public static final String INVENTORY_RELEASED = "inventory.released";
    public static final String LEDGER_POSTED = "ledger.posted";

    public static final String RETRY_SUFFIX = ".retry";
    public static final String DLQ_SUFFIX = ".dlq";

    /** Topics that have a provisioned {@code .retry}/{@code .dlq} pair in the contract. */
    public static final Set<String> WITH_RETRY_DLQ = Set.of(ORDER_PAID, PAYMENT_FAILED, LEDGER_POSTED);

    public static final Set<String> ALL_MAIN =
            Set.of(ORDER_CREATED, ORDER_PAID, PAYMENT_FAILED, INVENTORY_RELEASED, LEDGER_POSTED);

    private Topics() {}
}
