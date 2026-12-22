package com.devops.ticketing.gateway;

import static org.assertj.core.api.Assertions.assertThat;

import io.github.resilience4j.bulkhead.Bulkhead;
import io.github.resilience4j.bulkhead.BulkheadRegistry;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.circuitbreaker.CircuitBreakerRegistry;
import io.github.resilience4j.timelimiter.TimeLimiterRegistry;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.cloud.circuitbreaker.resilience4j.ReactiveResilience4JCircuitBreakerFactory;
import org.springframework.cloud.circuitbreaker.resilience4j.ReactiveResilience4jBulkheadProvider;
import org.springframework.cloud.circuitbreaker.resilience4j.Resilience4JConfigurationProperties;
import org.springframework.cloud.gateway.filter.GatewayFilter;
import org.springframework.cloud.gateway.filter.factory.SpringCloudCircuitBreakerFilterFactory;
import org.springframework.cloud.gateway.filter.factory.SpringCloudCircuitBreakerResilience4JFilterFactory;
import org.springframework.http.HttpStatus;
import org.springframework.mock.http.server.reactive.MockServerHttpRequest;
import org.springframework.mock.web.server.MockServerWebExchange;
import reactor.core.publisher.Mono;
import reactor.core.publisher.Sinks;
import reactor.test.StepVerifier;

/**
 * Wires the real Spring Cloud CircuitBreaker factory + gateway filter with the production GatewayConfig customizers
 * (bulkhead limit lowered to 5 only so the test can fill it) and checks what counts as a circuit-breaker failure.
 */
class CircuitBreakerBulkheadTest {
    private static final int LIMIT = 5;

    private BulkheadRegistry bulkheads;
    private CircuitBreakerRegistry breakers;
    private GatewayFilter filter;
    private final GatewayConfig config = new GatewayConfig();

    @BeforeEach
    void wire() {
        bulkheads = BulkheadRegistry.ofDefaults();
        breakers = CircuitBreakerRegistry.ofDefaults();
        var provider = new ReactiveResilience4jBulkheadProvider(bulkheads);
        config.bulkheadDefaults(LIMIT).customize(provider);
        var factory = new ReactiveResilience4JCircuitBreakerFactory(breakers, TimeLimiterRegistry.ofDefaults(), provider,
                new Resilience4JConfigurationProperties());
        config.circuitBreakerDefaults().customize(factory);
        @SuppressWarnings("unchecked")
        ObjectProvider<org.springframework.web.reactive.DispatcherHandler> none = org.mockito.Mockito.mock(ObjectProvider.class);
        var cfg = new SpringCloudCircuitBreakerFilterFactory.Config();
        cfg.setName("orders");
        cfg.setStatusCodes(java.util.Set.of("BAD_GATEWAY", "GATEWAY_TIMEOUT"));
        // same statusCodes as application.yml; no fallbackUri so a failure surfaces as an error we can observe
        filter = new SpringCloudCircuitBreakerResilience4JFilterFactory(factory, none).apply(cfg);
    }

    private MockServerWebExchange exchange() {
        return MockServerWebExchange.from(MockServerHttpRequest.post("/api/orders").build());
    }

    /** downstream answers with the given status immediately */
    private Mono<Void> answer(HttpStatus status) {
        MockServerWebExchange ex = exchange();
        return filter.filter(ex, e -> {
            e.getResponse().setStatusCode(status);
            return Mono.empty();
        }).onErrorResume(t -> Mono.empty());
    }

    private CircuitBreaker cb() {
        return breakers.circuitBreaker("orders");
    }

    @Test
    void bulkheadDefaultIsConfiguredNotSpringsHiddenTwentyFive() {
        answer(HttpStatus.CREATED).block();
        Bulkhead b = bulkheads.bulkhead("orders");
        assertThat(b.getBulkheadConfig().getMaxConcurrentCalls()).isEqualTo(LIMIT);
        assertThat(config.bulkheadDefaults(100)).isNotNull();
    }

    @Test
    void bulkheadRejectionsDoNotOpenTheCircuit() {
        // occupy every permit with in-flight calls that never finish
        List<Sinks.Empty<Void>> inflight = new ArrayList<>();
        for (int i = 0; i < LIMIT; i++) {
            Sinks.Empty<Void> never = Sinks.empty();
            inflight.add(never);
            filter.filter(exchange(), e -> never.asMono()).subscribe();
        }
        assertThat(bulkheads.bulkhead("orders").getMetrics().getAvailableConcurrentCalls()).isZero();

        int rejected = 0;
        for (int i = 0; i < 200; i++) {
            var rejectedErr = new java.util.concurrent.atomic.AtomicReference<Throwable>();
            filter.filter(exchange(), e -> Mono.empty()).onErrorResume(t -> {
                rejectedErr.set(t);
                return Mono.empty();
            }).block();
            if (rejectedErr.get() != null) rejected++;
        }
        assertThat(rejected).as("calls beyond the bulkhead are rejected").isEqualTo(200);
        assertThat(cb().getState()).isEqualTo(CircuitBreaker.State.CLOSED);
        assertThat(cb().getMetrics().getNumberOfFailedCalls()).as("bulkhead rejections are not failures").isZero();
        assertThat(cb().getMetrics().getNumberOfNotPermittedCalls()).isZero();
        inflight.forEach(Sinks.Empty::tryEmitEmpty);
    }

    @Test
    void businessStatusesDoNotOpenTheCircuit() {
        for (HttpStatus s : new HttpStatus[] {HttpStatus.CONFLICT, HttpStatus.PAYMENT_REQUIRED,
                HttpStatus.UNPROCESSABLE_ENTITY, HttpStatus.TOO_MANY_REQUESTS, HttpStatus.CREATED}) {
            for (int i = 0; i < 40; i++) answer(s).block();
        }
        assertThat(cb().getState()).isEqualTo(CircuitBreaker.State.CLOSED);
        assertThat(cb().getMetrics().getNumberOfFailedCalls()).isZero();
        // 200 calls went through a 30-call sliding window, all recorded as successes
        assertThat(cb().getMetrics().getNumberOfSuccessfulCalls()).isEqualTo(30);
    }

    @Test
    void badGatewayAndGatewayTimeoutDoOpenTheCircuit() {
        for (int i = 0; i < 20; i++) answer(HttpStatus.BAD_GATEWAY).block();
        assertThat(cb().getState()).isEqualTo(CircuitBreaker.State.OPEN);
    }

    @Test
    void connectionFailureOpensTheCircuit() {
        for (int i = 0; i < 20; i++) {
            StepVerifier.create(filter.filter(exchange(), e -> Mono.<Void>error(new java.net.ConnectException("refused")))
                    .onErrorResume(t -> Mono.empty())).verifyComplete();
        }
        assertThat(cb().getState()).isEqualTo(CircuitBreaker.State.OPEN);
    }

    /** TS-135: in a rush orders take 3-5 s and still succeed; the breaker used to reject everything for 10 s because of it. */
    @Test
    void ordersSlowerThanThreeSecondsButSuccessfulDoNotOpenTheCircuit() {
        answer(HttpStatus.CREATED).block();
        for (int i = 0; i < 40; i++) cb().onSuccess(5, java.util.concurrent.TimeUnit.SECONDS);
        assertThat(cb().getState()).isEqualTo(CircuitBreaker.State.CLOSED);
        for (int i = 0; i < 40; i++) cb().onSuccess(11, java.util.concurrent.TimeUnit.SECONDS);
        assertThat(cb().getState()).as("a really stuck downstream still opens it").isEqualTo(CircuitBreaker.State.OPEN);
    }
}
