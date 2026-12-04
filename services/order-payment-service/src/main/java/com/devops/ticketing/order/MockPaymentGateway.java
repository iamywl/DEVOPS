package com.devops.ticketing.order;

import java.math.BigDecimal;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ThreadLocalRandom;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * *** SIMULATION - NOT A REAL PAYMENT PROVIDER ***
 * Declines a configurable fraction of charges ({@code payment.mock.failure-rate}) after an artificial latency,
 * to exercise the failure -> payment.failed -> inventory compensation Saga. Like a real gateway it is
 * idempotent per order reference: a repeated charge for the same order returns the first outcome.
 * (State is in-memory; a real integration would pass the orderId as the provider's idempotency key.)
 */
@Component
public class MockPaymentGateway implements PaymentGateway {
    private final double failureRate;
    private final long latencyMs;
    private final long jitterMs;
    private final Map<String, Result> charges = new ConcurrentHashMap<>();

    public MockPaymentGateway(@Value("${payment.mock.failure-rate:0.0}") double failureRate,
                              @Value("${payment.mock.latency-ms:0}") long latencyMs,
                              @Value("${payment.mock.jitter-ms:0}") long jitterMs) {
        this.failureRate = failureRate;
        this.latencyMs = latencyMs;
        this.jitterMs = jitterMs;
    }

    @Override
    public Result charge(String orderId, BigDecimal amount) {
        return charges.computeIfAbsent(orderId, id -> {
            sleep(latencyMs + (jitterMs > 0 ? ThreadLocalRandom.current().nextLong(jitterMs + 1) : 0));
            if (ThreadLocalRandom.current().nextDouble() < failureRate) {
                return new Result(false, null, "CARD_DECLINED_SIMULATED");
            }
            return new Result(true, "mock-" + UUID.randomUUID(), null);
        });
    }

    @Override
    public void refund(String gatewayRef) {
        // simulation: nothing to undo
    }

    public int chargeCount() {
        return charges.size();
    }

    private static void sleep(long ms) {
        if (ms <= 0) return;
        try {
            Thread.sleep(ms);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
