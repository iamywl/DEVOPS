package com.devops.ticketing.catalog;

import static org.assertj.core.api.Assertions.assertThat;

import com.devops.ticketing.catalog.cache.CacheAside;
import com.devops.ticketing.catalog.cache.CacheProperties;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.springframework.data.redis.connection.RedisStandaloneConfiguration;
import org.springframework.data.redis.connection.lettuce.LettuceConnectionFactory;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

/** Needs Docker: ./gradlew :catalog-search-service:integrationTest */
@Tag("integration")
@Testcontainers
class CacheStampedeIT {
    @Container
    static final GenericContainer<?> REDIS = new GenericContainer<>("redis:7.4.12-alpine").withExposedPorts(6379);

    static CacheAside cache;
    static final ObjectMapper MAPPER = new ObjectMapper().findAndRegisterModules();

    @BeforeAll
    static void setUp() {
        var cf = new LettuceConnectionFactory(new RedisStandaloneConfiguration(REDIS.getHost(), REDIS.getMappedPort(6379)));
        cf.afterPropertiesSet();
        var redis = new StringRedisTemplate(cf);
        redis.afterPropertiesSet();
        var props = new CacheProperties(Duration.ofSeconds(30), Duration.ofSeconds(10), 0.0, 1.0,
                Duration.ofSeconds(5), Duration.ofSeconds(3), Duration.ofMillis(10), 20);
        cache = new CacheAside(redis, MAPPER, props, new SimpleMeterRegistry());
    }

    @Test
    void coldKeyHammeredByManyThreadsLoadsFromDbExactlyOnce() throws Exception {
        String key = "catalog:event:" + UUID.randomUUID();
        AtomicInteger dbCalls = new AtomicInteger();
        int threads = 100;
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        CountDownLatch go = new CountDownLatch(1);
        List<Future<String>> futures = new ArrayList<>();
        var type = MAPPER.constructType(String.class);
        for (int i = 0; i < threads; i++) {
            futures.add(pool.submit(() -> {
                go.await();
                return cache.<String>get(key, type, () -> {
                    dbCalls.incrementAndGet();
                    try {
                        Thread.sleep(300); // slow DB: the window where a stampede would happen
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                    }
                    return "payload";
                });
            }));
        }
        go.countDown();
        for (Future<String> f : futures) assertThat(f.get()).isEqualTo("payload");
        pool.shutdown();
        assertThat(dbCalls.get()).as("DB loads for one cold key").isEqualTo(1);
    }

    @Test
    void notFoundIsCachedNegativelySoMissesDoNotHammerTheDb() {
        String key = "catalog:event:missing-" + UUID.randomUUID();
        AtomicInteger dbCalls = new AtomicInteger();
        var type = MAPPER.constructType(String.class);
        for (int i = 0; i < 20; i++) {
            assertThat(cache.<String>get(key, type, () -> {
                dbCalls.incrementAndGet();
                return null;
            })).isNull();
        }
        assertThat(dbCalls.get()).isEqualTo(1);
    }
}
