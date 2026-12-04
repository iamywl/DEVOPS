package com.devops.ticketing.catalog.cache;

import com.devops.ticketing.common.web.ApiException;
import com.fasterxml.jackson.databind.JavaType;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import io.micrometer.core.instrument.MeterRegistry;
import java.time.Duration;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.Semaphore;
import java.util.concurrent.ThreadLocalRandom;
import java.util.function.Supplier;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;

/**
 * Redis Cache-Aside with two stampede defences:
 * <ol>
 *   <li><b>Probabilistic early expiration (XFetch)</b>: hot keys are refreshed by ONE lucky reader shortly before expiry.</li>
 *   <li><b>Redis mutex</b> ({@code SET lock NX PX}): on a real miss or an early refresh only the lock holder hits the DB;
 *       the others serve the stale value (early refresh) or poll the cache for the holder's result (miss).</li>
 * </ol>
 * If Redis is unavailable the loader is called directly (degraded but correct). A bounded semaphore prevents
 * the fallback from turning into a DB stampede.
 */
@Component
public class CacheAside {
    private static final Logger log = LoggerFactory.getLogger(CacheAside.class);
    private static final DefaultRedisScript<Long> UNLOCK = new DefaultRedisScript<>(
            "if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) else return 0 end", Long.class);

    private final StringRedisTemplate redis;
    private final ObjectMapper mapper;
    private final CacheProperties props;
    private final MeterRegistry meters;
    private final Semaphore fallback;

    public CacheAside(StringRedisTemplate redis, ObjectMapper mapper, CacheProperties props, MeterRegistry meters) {
        this.redis = redis;
        this.mapper = mapper;
        this.props = props;
        this.meters = meters;
        this.fallback = new Semaphore(props.fallbackConcurrency());
    }

    public JavaType listOf(Class<?> type) {
        return mapper.getTypeFactory().constructCollectionType(List.class, type);
    }

    private void count(String result) {
        meters.counter("catalog.cache", "result", result).increment();
    }

    /** @return the cached/loaded value, or null if the loader returned null (cached negatively). */
    public <T> T get(String key, JavaType type, Supplier<T> loader) {
        JsonNode entry;
        try {
            entry = read(key);
        } catch (RuntimeException e) {
            count("redis_error");
            log.warn("redis read failed for {}: {}", key, e.toString());
            return loadBounded(loader);
        }
        long now = System.currentTimeMillis();
        if (entry != null) {
            boolean early = XFetch.shouldRefreshEarly(now, entry.path("e").asLong(), entry.path("d").asLong(),
                    props.beta(), ThreadLocalRandom.current().nextDouble());
            if (!early) {
                count("hit");
                return decode(entry, type);
            }
            String token = tryLock(key);
            if (token == null) {
                count("stale_served");
                return decode(entry, type);
            }
            try {
                count("early_refresh");
                return loadAndStore(key, type, loader);
            } finally {
                unlock(key, token);
            }
        }

        String token = tryLock(key);
        if (token != null) {
            try {
                JsonNode again = read(key); // double-check: a previous holder may just have filled it
                if (again != null) {
                    count("hit");
                    return decode(again, type);
                }
                count("miss");
                return loadAndStore(key, type, loader);
            } finally {
                unlock(key, token);
            }
        }
        long deadline = System.nanoTime() + props.waitTimeout().toNanos();
        while (System.nanoTime() < deadline) {
            sleep(props.waitPoll().toMillis());
            JsonNode filled = read(key);
            if (filled != null) {
                count("wait_hit");
                return decode(filled, type);
            }
        }
        count("wait_timeout");
        return loadBounded(loader);
    }

    private <T> T loadBounded(Supplier<T> loader) {
        if (!fallback.tryAcquire()) {
            throw new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "CACHE_BUSY", "catalog temporarily overloaded");
        }
        try {
            count("fallback");
            return loader.get();
        } finally {
            fallback.release();
        }
    }

    private <T> T loadAndStore(String key, JavaType type, Supplier<T> loader) {
        long t0 = System.nanoTime();
        T value = loader.get();
        long deltaMs = Math.max(1, (System.nanoTime() - t0) / 1_000_000);
        Duration base = value == null ? props.negativeTtl() : props.ttl();
        double jitter = 1.0 + props.jitterRatio() * (ThreadLocalRandom.current().nextDouble() * 2 - 1);
        long ttlMs = Math.max(1000, (long) (base.toMillis() * jitter));
        try {
            ObjectNode node = mapper.createObjectNode();
            node.put("e", System.currentTimeMillis() + ttlMs);
            node.put("d", deltaMs);
            node.put("n", value == null);
            if (value != null) node.set("v", mapper.valueToTree(value));
            redis.opsForValue().set(key, mapper.writeValueAsString(node), Duration.ofMillis(ttlMs));
        } catch (Exception e) {
            count("redis_error");
            log.warn("redis write failed for {}: {}", key, e.toString());
        }
        return value;
    }

    private JsonNode read(String key) {
        String raw = redis.opsForValue().get(key);
        if (raw == null) return null;
        try {
            return mapper.readTree(raw);
        } catch (Exception e) {
            return null; // corrupt entry behaves like a miss
        }
    }

    private <T> T decode(JsonNode entry, JavaType type) {
        if (entry.path("n").asBoolean(false)) return null;
        try {
            return mapper.readValue(mapper.treeAsTokens(entry.get("v")), type);
        } catch (Exception e) {
            throw new IllegalStateException("cannot decode cached value", e);
        }
    }

    private String tryLock(String key) {
        try {
            String token = UUID.randomUUID().toString();
            Boolean ok = redis.opsForValue().setIfAbsent("lock:" + key, token, props.lockTtl());
            return Boolean.TRUE.equals(ok) ? token : null;
        } catch (RuntimeException e) {
            return null;
        }
    }

    private void unlock(String key, String token) {
        try {
            redis.execute(UNLOCK, List.of("lock:" + key), token);
        } catch (RuntimeException e) {
            log.debug("unlock failed for {} (lock will expire): {}", key, e.toString());
        }
    }

    private static void sleep(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
