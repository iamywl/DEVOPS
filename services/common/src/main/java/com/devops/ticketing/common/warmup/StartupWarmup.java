package com.devops.ticketing.common.warmup;

import io.micrometer.core.instrument.MeterRegistry;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.ApplicationListener;

/**
 * Runs synchronously inside ApplicationReadyEvent. Spring Boot publishes ReadinessState.ACCEPTING_TRAFFIC only
 * after all ApplicationReadyEvent listeners return, so until then /actuator/health/readiness is OUT_OF_SERVICE
 * (state is REFUSING_TRAFFIC since startup) while the web server already serves our loopback requests.
 * Bounded by maxDuration; never throws, so a failed warm-up cannot block startup.
 */
public class StartupWarmup implements ApplicationListener<ApplicationReadyEvent> {
    private static final Logger log = LoggerFactory.getLogger(StartupWarmup.class);

    /** Sends one GET to the application port; returns the HTTP status or throws. */
    @FunctionalInterface
    public interface Requester {
        int get(String path, Duration timeout) throws Exception;
    }

    private final WarmupProperties props;
    private final Requester requester;
    private final MeterRegistry registry;

    public StartupWarmup(WarmupProperties props, Requester requester, MeterRegistry registry) {
        this.props = props;
        this.requester = requester;
        this.registry = registry;
    }

    @Override
    public void onApplicationEvent(ApplicationReadyEvent event) {
        run();
    }

    /** Visible for tests. */
    public void run() {
        List<String> paths = props.getPaths();
        long start = System.nanoTime();
        AtomicInteger sent = new AtomicInteger(), ok = new AtomicInteger(), failed = new AtomicInteger();
        if (!paths.isEmpty() && props.getRequests() > 0) {
            long deadline = start + props.getMaxDuration().toNanos();
            int threads = Math.max(1, props.getConcurrency());
            ExecutorService pool = Executors.newFixedThreadPool(threads, r -> {
                Thread t = new Thread(r, "startup-warmup");
                t.setDaemon(true);
                return t;
            });
            try {
                for (int t = 0; t < threads; t++) {
                    pool.execute(() -> {
                        int i;
                        while (System.nanoTime() < deadline && (i = sent.getAndIncrement()) < props.getRequests()) {
                            try {
                                int status = requester.get(paths.get(i % paths.size()), props.getRequestTimeout());
                                if (status >= 200 && status < 400) ok.incrementAndGet(); else failed.incrementAndGet();
                            } catch (Exception e) {
                                failed.incrementAndGet();
                            }
                        }
                    });
                }
            } finally {
                pool.shutdown();
                try {
                    if (!pool.awaitTermination(props.getMaxDuration().toNanos() + props.getRequestTimeout().toNanos(), TimeUnit.NANOSECONDS)) {
                        pool.shutdownNow();
                    }
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    pool.shutdownNow();
                }
            }
        }
        Duration took = Duration.ofNanos(System.nanoTime() - start);
        log.info("startup warm-up finished: ok={} failed={} took_ms={} (readiness flips to UP now)", ok.get(), failed.get(), took.toMillis());
        if (registry != null) {
            registry.gauge("platform.warmup.duration.seconds", took.toNanos() / 1e9);
            registry.gauge("platform.warmup.requests.ok", ok.get());
            registry.gauge("platform.warmup.requests.failed", failed.get());
        }
    }
}
