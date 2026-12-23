package com.devops.ticketing.order;

import java.math.BigDecimal;

/** Payment provider port. The only implementation shipped is a simulation ({@link MockPaymentGateway}). */
public interface PaymentGateway {
    record Result(boolean success, String gatewayRef, String failureReason) {}

    /** Must be idempotent per {@code orderId}: repeating the call never charges twice. */
    Result charge(String orderId, BigDecimal amount);

    /**
     * Cancels whatever was charged for {@code orderId}. Addressed by order, not by approval number: after a crash the
     * caller does not know whether the charge went through (TS-146). Must be idempotent, must succeed when nothing was
     * charged, and must make a later {@link #charge} for the same order fail.
     */
    void refund(String orderId);
}
