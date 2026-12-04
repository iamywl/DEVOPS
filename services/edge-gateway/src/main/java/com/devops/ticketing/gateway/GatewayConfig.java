package com.devops.ticketing.gateway;

import io.github.resilience4j.circuitbreaker.CircuitBreakerConfig;
import io.github.resilience4j.timelimiter.TimeLimiterConfig;
import java.time.Duration;
import org.springframework.cloud.circuitbreaker.resilience4j.ReactiveResilience4JCircuitBreakerFactory;
import org.springframework.cloud.circuitbreaker.resilience4j.Resilience4JConfigBuilder;
import org.springframework.cloud.client.circuitbreaker.Customizer;
import org.springframework.cloud.gateway.filter.ratelimit.KeyResolver;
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
                        .slowCallDurationThreshold(Duration.ofSeconds(3))
                        .slowCallRateThreshold(80)
                        .waitDurationInOpenState(Duration.ofSeconds(10))
                        .permittedNumberOfCallsInHalfOpenState(5)
                        .build())
                .timeLimiterConfig(TimeLimiterConfig.custom()
                        .timeoutDuration("orders".equals(id) ? Duration.ofSeconds(20) : Duration.ofSeconds(5))
                        .build())
                .build());
    }
}
