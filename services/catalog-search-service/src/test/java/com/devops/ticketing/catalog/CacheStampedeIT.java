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

    static CacheAside cache;          // L1 disabled: exercises Redis + stampede semantics exactly as before
    static CacheAside l1Cache;        // L1 enabled (long TTL so it cannot expire mid-test)
    static StringRedisTemplate redis;
    static SimpleMeterRegistry l1Meters = new SimpleMeterRegistry();
    static final ObjectMapper MAPPER = new ObjectMapper().findAndRegisterModules();

    @BeforeAll
    static void setUp() {
        var cf = new LettuceConnectionFactory(new RedisStandaloneConfiguration(REDIS.getHost(), REDIS.getMappedPort(6379)));
        cf.afterPropertiesSet();
        redis = new StringRedisTemplate(cf);
        redis.afterPropertiesSet();
        var props = new CacheProperties(Duration.ofSeconds(30), Duration.ofSeconds(10), 0.0, 1.0,
                Duration.ofSeconds(5), Duration.ofSeconds(3), Duration.ofMillis(10), 20,
                Duration.ZERO, 0.0, 0, 0);
        cache = new CacheAside(redis, MAPPER, props, new SimpleMeterRegistry());
        var l1Props = new CacheProperties(Duration.ofSeconds(30), Duration.ofSeconds(10), 0.0, 1.0,
                Duration.ofSeconds(5), Duration.ofSeconds(3), Duration.ofMillis(10), 20,
                Duration.ofSeconds(60), 0.0, 100, 1 << 20);
        l1Cache = new CacheAside(redis, MAPPER, l1Props, l1Meters);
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

    record Item(String id, java.math.BigDecimal price, java.time.Instant at) {}

    private static double count(String result) {
        var c = l1Meters.find(result.equals("l1") ? "catalog.cache.l1" : "catalog.cache").tag("result", result.equals("l1") ? "hit" : result).counter();
        return c == null ? 0 : c.count();
    }

    @Test
    void l1ServesRepeatedReadsWithoutRedisOrLoaderAndKeepsJsonShape() throws Exception {
        String key = "catalog:event:l1-" + UUID.randomUUID();
        AtomicInteger dbCalls = new AtomicInteger();
        var item = new Item("e1", new java.math.BigDecimal("220000.00"), java.time.Instant.parse("2027-03-20T10:00:00Z"));
        double l1Before = count("l1");
        double hitBefore = count("hit");
        byte[] first = l1Cache.getJson(key, () -> { dbCalls.incrementAndGet(); return item; }).body();
        assertThat(MAPPER.readTree(first).path("price").decimalValue()).isEqualByComparingTo("220000.00");
        // remove it from Redis: only L1 can serve now
        redis.delete(key);
        for (int i = 0; i < 50; i++) {
            assertThat(l1Cache.getJson(key, () -> { dbCalls.incrementAndGet(); return item; }).body()).isEqualTo(first);
        }
        assertThat(dbCalls.get()).isEqualTo(1);
        assertThat(count("l1") - l1Before).as("L1 share").isEqualTo(50);
        assertThat(count("hit") - hitBefore).as("L1 hits also count as cache hits").isEqualTo(50);
    }

    @Test
    void l1CachesNegativeEntries() {
        String key = "catalog:event:l1-missing-" + UUID.randomUUID();
        AtomicInteger dbCalls = new AtomicInteger();
        for (int i = 0; i < 20; i++) {
            assertThat(l1Cache.getJson(key, () -> { dbCalls.incrementAndGet(); return null; }).negative()).isTrue();
        }
        assertThat(dbCalls.get()).isEqualTo(1);
    }

    @Test
    void redisHitIsSlicedAsRawJsonAndPopulatesL1() throws Exception {
        // an entry written by the previous implementation (tree-serialized envelope, v first/last, extra spacing irrelevant)
        String key = "catalog:event:legacy-" + UUID.randomUUID();
        long exp = System.currentTimeMillis() + 60_000;
        String v = "[{\"id\":\"a}\\\"{\",\"n\":[1,2,{\"x\":null}]},\"\\u00ea\\ud55c\"]";
        redis.opsForValue().set(key, "{\"e\":" + exp + ",\"d\":5,\"n\":false,\"v\":" + v + "}", Duration.ofSeconds(60));
        double hit = count("hit");
        byte[] body = l1Cache.getJson(key, () -> { throw new AssertionError("loader must not run"); }).body();
        assertThat(new String(body, java.nio.charset.StandardCharsets.UTF_8)).isEqualTo(v);
        assertThat(count("hit") - hit).isEqualTo(1);
        redis.delete(key);
        assertThat(l1Cache.getJson(key, () -> { throw new AssertionError("L1 must serve"); }).body()).isEqualTo(body);
    }

    @Test
    void corruptRedisEntryBehavesLikeAMiss() {
        String key = "catalog:event:corrupt-" + UUID.randomUUID();
        redis.opsForValue().set(key, "{not json", Duration.ofSeconds(60));
        AtomicInteger dbCalls = new AtomicInteger();
        assertThat(cache.<String>get(key, MAPPER.constructType(String.class), () -> { dbCalls.incrementAndGet(); return "ok"; }))
                .isEqualTo("ok");
        assertThat(dbCalls.get()).isEqualTo(1);
    }
}
