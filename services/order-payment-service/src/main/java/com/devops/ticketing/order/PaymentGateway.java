package com.devops.ticketing.order;

import java.math.BigDecimal;

/** Payment provider port. The only implementation shipped is a simulation ({@link MockPaymentGateway}). */
public interface PaymentGateway {
    record Result(boolean success, String gatewayRef, String failureReason) {}

    /** Must be idempotent per {@code orderId}: repeating the call never charges twice. */
    Result charge(String orderId, BigDecimal amount);

    void refund(String gatewayRef);
}
