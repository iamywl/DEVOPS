package com.devops.ticketing.catalog.cache;

import com.devops.ticketing.common.web.ApiException;
import com.fasterxml.jackson.databind.JavaType;
import com.fasterxml.jackson.core.JsonParser;
import com.fasterxml.jackson.core.JsonToken;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.Gauge;
import io.micrometer.core.instrument.MeterRegistry;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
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

    /** A cached/loaded response body. {@code body == null} means "negative entry" (the loader returned null). */
    public record Json(byte[] body) {
        public boolean negative() {
            return body == null;
        }
    }

    /** Parsed Redis envelope {@code {"e":expiryMs,"d":deltaMs,"n":negative,"v":<value>}}; v kept as raw JSON bytes. */
    private record Envelope(long e, long d, boolean n, byte[] v) {}

    private final StringRedisTemplate redis;
    private final ObjectMapper mapper;
    private final CacheProperties props;
    private final MeterRegistry meters;
    private final Semaphore fallback;
    private final L1Cache l1;
    private final Counter l1HitCounter;
    private final ConcurrentHashMap<String, Counter> counters = new ConcurrentHashMap<>();

    public CacheAside(StringRedisTemplate redis, ObjectMapper mapper, CacheProperties props, MeterRegistry meters) {
        this.redis = redis;
        this.mapper = mapper;
        this.props = props;
        this.meters = meters;
        this.fallback = new Semaphore(props.fallbackConcurrency());
        this.l1 = new L1Cache(props.l1Ttl().toNanos(), props.l1JitterRatio(), props.l1MaxEntries(), props.l1MaxBytes(),
                System::nanoTime);
        for (String r : List.of("hit", "miss", "stale_served", "early_refresh", "wait_hit", "wait_timeout",
                "fallback", "redis_error")) {
            counter(r);
        }
        this.l1HitCounter = meters.counter("catalog.cache.l1", "result", "hit");
        Gauge.builder("catalog.cache.l1.entries", l1, L1Cache::entries).register(meters);
        Gauge.builder("catalog.cache.l1.bytes", l1, L1Cache::bytes).register(meters);
    }

    public JavaType listOf(Class<?> type) {
        return mapper.getTypeFactory().constructCollectionType(List.class, type);
    }

    private Counter counter(String result) {
        return counters.computeIfAbsent(result, r -> meters.counter("catalog.cache", "result", r));
    }

    private void count(String result) {
        counter(result).increment();
    }

    /** Typed convenience wrapper over {@link #getJson}: decodes the JSON body. @return null for a negative entry. */
    public <T> T get(String key, JavaType type, Supplier<T> loader) {
        Json j = getJson(key, loader);
        if (j.negative()) return null;
        try {
            return mapper.readValue(j.body(), type);
        } catch (Exception e) {
            throw new IllegalStateException("cannot decode cached value", e);
        }
    }

    /**
     * Hot path for the controllers: returns the value as serialized JSON bytes (L1 -> Redis -> loader).
     * Result counters (catalog_cache_total): hit (L1 or Redis; the L1 share is catalog_cache_l1_total{result="hit"}) | miss | stale_served | early_refresh | wait_hit | wait_timeout | fallback | redis_error.
     */
    public <T> Json getJson(String key, Supplier<T> loader) {
        L1Cache.Entry hot = l1.get(key);
        if (hot != null) {
            // result="hit" keeps its meaning "served without touching the DB" (dashboards, smoke.sh and
            // sre/scripts/cache-ratio.sh read it); the L1 share is a separate counter, NOT part of catalog_cache_total.
            count("hit");
            l1HitCounter.increment();
            return new Json(hot.body());
        }
        Envelope entry;
        try {
            entry = read(key);
        } catch (RuntimeException e) {
            count("redis_error");
            log.warn("redis read failed for {}: {}", key, e.toString());
            return serialize(loadBounded(loader));
        }
        long now = System.currentTimeMillis();
        if (entry != null) {
            boolean early = XFetch.shouldRefreshEarly(now, entry.e(), entry.d(),
                    props.beta(), ThreadLocalRandom.current().nextDouble());
            if (!early) {
                count("hit");
                return fromRedis(key, entry, true);
            }
            String token = tryLock(key);
            if (token == null) {
                count("stale_served");
                return fromRedis(key, entry, false);
            }
            try {
                count("early_refresh");
                return loadAndStore(key, loader);
            } finally {
                unlock(key, token);
            }
        }

        String token = tryLock(key);
        if (token != null) {
            try {
                Envelope again = read(key); // double-check: a previous holder may just have filled it
                if (again != null) {
                    count("hit");
                    return fromRedis(key, again, true);
                }
                count("miss");
                return loadAndStore(key, loader);
            } finally {
                unlock(key, token);
            }
        }
        long deadline = System.nanoTime() + props.waitTimeout().toNanos();
        while (System.nanoTime() < deadline) {
            sleep(props.waitPoll().toMillis());
            Envelope filled = read(key);
            if (filled != null) {
                count("wait_hit");
                return fromRedis(key, filled, true);
            }
        }
        count("wait_timeout");
        return serialize(loadBounded(loader));
    }

    private Json fromRedis(String key, Envelope entry, boolean admitToL1) {
        byte[] body = entry.n() ? null : entry.v();
        if (admitToL1) l1.put(key, body);
        return new Json(body);
    }

    private <T> Json serialize(T value) {
        if (value == null) return new Json(null);
        try {
            return new Json(mapper.writeValueAsBytes(value));
        } catch (Exception e) {
            throw new IllegalStateException("cannot serialize value", e);
        }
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

    private <T> Json loadAndStore(String key, Supplier<T> loader) {
        long t0 = System.nanoTime();
        T value = loader.get();
        long deltaMs = Math.max(1, (System.nanoTime() - t0) / 1_000_000);
        Json json = serialize(value);
        Duration base = value == null ? props.negativeTtl() : props.ttl();
        double jitter = 1.0 + props.jitterRatio() * (ThreadLocalRandom.current().nextDouble() * 2 - 1);
        long ttlMs = Math.max(1000, (long) (base.toMillis() * jitter));
        try {
            // same wire format as before ({e,d,n,v}, v last) so old and new pods can share keys during a rolling deploy
            StringBuilder sb = new StringBuilder(64 + (json.body() == null ? 0 : json.body().length));
            sb.append("{\"e\":").append(System.currentTimeMillis() + ttlMs)
              .append(",\"d\":").append(deltaMs)
              .append(",\"n\":").append(value == null);
            if (value != null) sb.append(",\"v\":").append(new String(json.body(), StandardCharsets.UTF_8));
            sb.append('}');
            redis.opsForValue().set(key, sb.toString(), Duration.ofMillis(ttlMs));
        } catch (Exception e) {
            count("redis_error");
            log.warn("redis write failed for {}: {}", key, e.toString());
        }
        l1.put(key, json.body());
        return json;
    }

    /** Streams the envelope once; "v" is sliced out as raw JSON text (no tree, no databind). Corrupt entry == miss. */
    private Envelope read(String key) {
        String raw = redis.opsForValue().get(key);
        if (raw == null) return null;
        try (JsonParser p = mapper.getFactory().createParser(raw)) {
            if (p.nextToken() != JsonToken.START_OBJECT) return null;
            long e = 0, d = 0;
            boolean n = false;
            byte[] v = null;
            while (p.nextToken() == JsonToken.FIELD_NAME) {
                String name = p.currentName();
                JsonToken t = p.nextToken();
                switch (name) {
                    case "e" -> e = p.getLongValue();
                    case "d" -> d = p.getLongValue();
                    case "n" -> n = t == JsonToken.VALUE_TRUE;
                    case "v" -> {
                        int start = (int) p.currentTokenLocation().getCharOffset();
                        if (t.isScalarValue()) p.getText(); // parsers finish strings lazily: force it so the end offset is exact
                        else p.skipChildren();
                        int end = (int) p.currentLocation().getCharOffset();
                        v = raw.substring(start, end).getBytes(StandardCharsets.UTF_8);
                    }
                    default -> p.skipChildren();
                }
            }
            if (!n && v == null) return null;
            return new Envelope(e, d, n, v);
        } catch (Exception ex) {
            return null; // corrupt entry behaves like a miss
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
