package com.devops.ticketing.gateway;

import io.github.resilience4j.bulkhead.BulkheadConfig;
import io.github.resilience4j.bulkhead.BulkheadFullException;
import io.github.resilience4j.circuitbreaker.CircuitBreakerConfig;
import io.github.resilience4j.timelimiter.TimeLimiterConfig;
import java.time.Duration;
import org.springframework.cloud.circuitbreaker.resilience4j.ReactiveResilience4JCircuitBreakerFactory;
import org.springframework.cloud.circuitbreaker.resilience4j.ReactiveResilience4jBulkheadProvider;
import org.springframework.cloud.circuitbreaker.resilience4j.Resilience4JConfigBuilder;
import org.springframework.cloud.circuitbreaker.resilience4j.Resilience4jBulkheadConfigurationBuilder;
import org.springframework.cloud.client.circuitbreaker.Customizer;
import org.springframework.cloud.gateway.filter.ratelimit.KeyResolver;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import reactor.core.publisher.Mono;

@Configuration
class GatewayConfig {

    /** Rate-limit key: the admitted ticket when known (orders), else the client IP. Stored under ratelimit:* style keys. */
    @Bean
    KeyResolver clientKeyResolver(GatewayProperties props) {
        return exchange -> {
            Object ticket = exchange.getAttribute(AdmissionTokenFilter.TICKET_ATTR);
            if (ticket != null) return Mono.just("ratelimit:ticket:" + ticket);
            String ip = null;
            if (props.trustForwardedFor()) {
                String xff = exchange.getRequest().getHeaders().getFirst("X-Forwarded-For");
                if (xff != null && !xff.isBlank()) ip = xff.split(",")[0].trim();
            }
            if (ip == null && exchange.getRequest().getRemoteAddress() != null
                    && exchange.getRequest().getRemoteAddress().getAddress() != null) {
                ip = exchange.getRequest().getRemoteAddress().getAddress().getHostAddress();
            }
            return Mono.just("ratelimit:ip:" + (ip == null ? "unknown" : ip));
        };
    }

    @Bean
    Customizer<ReactiveResilience4JCircuitBreakerFactory> circuitBreakerDefaults() {
        return factory -> factory.configureDefault(id -> new Resilience4JConfigBuilder(id)
                .circuitBreakerConfig(CircuitBreakerConfig.custom()
                        .slidingWindowSize(30)
                        .minimumNumberOfCalls(15)
                        .failureRateThreshold(50)
                        // TS-135: orders queue behind the DB pool in a rush. A 201 that took 4 s is a success, not a sick
                        // downstream; with 3 s the breaker rejected every order for 10 s although 0 calls had failed.
                        .slowCallDurationThreshold("orders".equals(id) ? Duration.ofSeconds(10) : Duration.ofSeconds(3))
                        .slowCallRateThreshold(80)
                        .waitDurationInOpenState(Duration.ofSeconds(10))
                        .permittedNumberOfCallsInHalfOpenState(5)
                        // A bulkhead rejection is local back-pressure, not evidence that the downstream is sick (G1/TS-055).
                        .ignoreExceptions(BulkheadFullException.class)
                        .build())
                .timeLimiterConfig(TimeLimiterConfig.custom()
                        .timeoutDuration("orders".equals(id) ? Duration.ofSeconds(20) : Duration.ofSeconds(5))
                        .build())
                .build());
    }

    /**
     * The reactive Spring Cloud CircuitBreaker ALWAYS wraps every route in a Resilience4j semaphore bulkhead
     * (ReactiveResilience4JAutoConfiguration logs "Ignoring enableSemaphoreDefaultBulkhead=false"); with no
     * configuration it uses BulkheadConfig.DEFAULT = 25 concurrent calls, maxWait 0. That is where the per-pod 25 came from.
     * It cannot be switched off, so it is sized to the downstream instead: order-payment Tomcat = 200 threads/pod x 3 pods
     * = 600 concurrent requests; gateway HPA max 6 pods -> 600 / 6 = 100 per gateway pod. Hikari (30/pod) is the
     * tighter limit and queues inside the order service; the gateway limit only has to stop a thread-pool meltdown.
     */
    @Bean
    Customizer<ReactiveResilience4jBulkheadProvider> bulkheadDefaults(
            @Value("${gateway.bulkhead.max-concurrent-calls:100}") int maxConcurrentCalls) {
        return provider -> provider.configureDefault(id -> new Resilience4jBulkheadConfigurationBuilder()
                .bulkheadConfig(BulkheadConfig.custom()
                        .maxConcurrentCalls(maxConcurrentCalls)
                        .maxWaitDuration(Duration.ZERO)
                        .build())
                .build());
    }
}
