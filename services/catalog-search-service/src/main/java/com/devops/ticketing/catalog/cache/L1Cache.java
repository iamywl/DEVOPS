package com.devops.ticketing.catalog.cache;

import java.util.Iterator;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ThreadLocalRandom;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.LongSupplier;

/**
 * Tiny bounded in-process cache in front of Redis. Values are the already-serialized JSON bytes (a {@code null}
 * body is a negative entry), so a hit costs one hash lookup: no Redis round-trip, no parse, no re-serialization.
 * Staleness is bounded by the (jittered) TTL. Bounds: {@code maxEntries} and {@code maxBytes}; when full, expired
 * entries are swept first and a new entry is simply not admitted if there is still no room (no eviction churn on
 * the hot path; a rejected key just keeps being served from Redis).
 */
public final class L1Cache {
    /** @param body serialized JSON, or null for a negative (not-found) entry */
    public record Entry(byte[] body, long expiresAtNanos) {
        public boolean negative() {
            return body == null;
        }
    }

    private final Map<String, Entry> map = new ConcurrentHashMap<>();
    private final AtomicLong bytes = new AtomicLong();
    private final long ttlNanos;
    private final double jitterRatio;
    private final int maxEntries;
    private final long maxBytes;
    private final LongSupplier nanoTime;

    public L1Cache(long ttlNanos, double jitterRatio, int maxEntries, long maxBytes, LongSupplier nanoTime) {
        this.ttlNanos = ttlNanos;
        this.jitterRatio = jitterRatio;
        this.maxEntries = maxEntries;
        this.maxBytes = maxBytes;
        this.nanoTime = nanoTime;
    }

    public boolean enabled() {
        return ttlNanos > 0;
    }

    /** @return the live entry, or null if absent/expired (an expired entry is removed). */
    public Entry get(String key) {
        Entry e = map.get(key);
        if (e == null) return null;
        if (nanoTime.getAsLong() - e.expiresAtNanos >= 0) {
            if (map.remove(key, e)) bytes.addAndGet(-size(e));
            return null;
        }
        return e;
    }

    /** @return true if admitted */
    public boolean put(String key, byte[] body) {
        if (!enabled()) return false;
        long add = body == null ? 0 : body.length;
        if (add > maxBytes) return false;
        Entry old = map.get(key);
        if (old == null && (map.size() >= maxEntries || bytes.get() + add > maxBytes)) {
            sweep();
            if (map.size() >= maxEntries || bytes.get() + add > maxBytes) return false;
        }
        double jitter = 1.0 + jitterRatio * (ThreadLocalRandom.current().nextDouble() * 2 - 1);
        Entry e = new Entry(body, nanoTime.getAsLong() + Math.max(1, (long) (ttlNanos * jitter)));
        Entry prev = map.put(key, e);
        bytes.addAndGet(size(e) - (prev == null ? 0 : size(prev)));
        return true;
    }

    private void sweep() {
        long now = nanoTime.getAsLong();
        for (Iterator<Map.Entry<String, Entry>> it = map.entrySet().iterator(); it.hasNext(); ) {
            Map.Entry<String, Entry> me = it.next();
            if (now - me.getValue().expiresAtNanos >= 0 && map.remove(me.getKey(), me.getValue())) {
                bytes.addAndGet(-size(me.getValue()));
            }
        }
    }

    public int entries() {
        return map.size();
    }

    public long bytes() {
        return bytes.get();
    }

    private static long size(Entry e) {
        return e.body == null ? 0 : e.body.length;
    }
}
