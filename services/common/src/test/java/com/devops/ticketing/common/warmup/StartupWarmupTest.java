package com.devops.ticketing.common.warmup;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Duration;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.availability.ApplicationAvailability;
import org.springframework.boot.availability.ApplicationAvailabilityBean;
import org.springframework.boot.availability.ReadinessState;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

class StartupWarmupTest {
    static final AtomicReference<ReadinessState> DURING = new AtomicReference<>();
    static final AtomicReference<ApplicationAvailability> AVAIL = new AtomicReference<>();
    static final AtomicInteger CALLS = new AtomicInteger();
    static volatile int status = 200;

    @Configuration
    static class App {
        @Bean StartupWarmup.Requester requester() {
            return (path, t) -> {
                CALLS.incrementAndGet();
                DURING.set(AVAIL.get().getReadinessState()); // observed while the warm-up request is in flight
                return status;
            };
        }
        @Bean WarmupProperties props() {
            WarmupProperties p = new WarmupProperties();
            p.setRequests(10);
            p.setPaths(java.util.List.of("/a", "/b"));
            return p;
        }
        @Bean StartupWarmup warmup(WarmupProperties p, StartupWarmup.Requester r) { return new StartupWarmup(p, r, null); }
        @Bean ApplicationAvailabilityBean availability() { ApplicationAvailabilityBean b = new ApplicationAvailabilityBean(); AVAIL.set(b); return b; }
    }

    private ConfigurableApplicationContext start() {
        CALLS.set(0);
        DURING.set(null);
        return new SpringApplicationBuilder(App.class).web(WebApplicationType.NONE).run();
    }

    @Test
    void readinessIsRefusedDuringWarmupAndAcceptingAfter() {
        status = 200;
        try (ConfigurableApplicationContext ctx = start()) {
            assertThat(CALLS.get()).isEqualTo(10);
            assertThat(DURING.get()).isEqualTo(ReadinessState.REFUSING_TRAFFIC); // actuator reports OUT_OF_SERVICE
            assertThat(ctx.getBean(ApplicationAvailability.class).getReadinessState()).isEqualTo(ReadinessState.ACCEPTING_TRAFFIC);
        }
    }

    @Test
    void failingWarmupStillEndsAccepting() {
        status = 500;
        try (ConfigurableApplicationContext ctx = start()) {
            assertThat(ctx.getBean(ApplicationAvailability.class).getReadinessState()).isEqualTo(ReadinessState.ACCEPTING_TRAFFIC);
        }
    }

    @Test
    void hangingRequestsAreBoundedByMaxDuration() throws Exception {
        WarmupProperties p = new WarmupProperties();
        p.setRequests(1000);
        p.setConcurrency(2);
        p.setMaxDuration(Duration.ofMillis(300));
        p.setPaths(java.util.List.of("/a"));
        CountDownLatch never = new CountDownLatch(1);
        long t0 = System.nanoTime();
        new StartupWarmup(p, (path, t) -> { never.await(100, TimeUnit.MILLISECONDS); return 200; }, null).run();
        assertThat(Duration.ofNanos(System.nanoTime() - t0)).isLessThan(Duration.ofSeconds(5));
    }
}
