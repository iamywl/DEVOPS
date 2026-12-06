package com.devops.ticketing.catalog;

import static org.assertj.core.api.Assertions.assertThat;

import com.devops.ticketing.catalog.cache.L1Cache;
import java.util.concurrent.atomic.AtomicLong;
import org.junit.jupiter.api.Test;

class L1CacheTest {
    private static final long SEC = 1_000_000_000L;
    private final AtomicLong clock = new AtomicLong(1_000 * SEC);

    private L1Cache cache(long ttlNanos, double jitter, int maxEntries, long maxBytes) {
        return new L1Cache(ttlNanos, jitter, maxEntries, maxBytes, clock::get);
    }

    @Test
    void servesUntilTtlThenExpires() {
        L1Cache c = cache(SEC, 0.0, 10, 1024);
        assertThat(c.put("k", "{\"a\":1}".getBytes())).isTrue();
        assertThat(c.get("k").body()).isEqualTo("{\"a\":1}".getBytes());
        clock.addAndGet(SEC - 1);
        assertThat(c.get("k")).as("still live 1ns before expiry").isNotNull();
        clock.addAndGet(1);
        assertThat(c.get("k")).as("expired exactly at TTL").isNull();
        assertThat(c.entries()).isZero();
        assertThat(c.bytes()).isZero();
    }

    @Test
    void jitterKeepsExpiryWithinRatio() {
        L1Cache c = cache(10 * SEC, 0.2, 1000, 1 << 20);
        for (int i = 0; i < 200; i++) c.put("k" + i, new byte[] {1});
        clock.addAndGet(8 * SEC - 1);
        for (int i = 0; i < 200; i++) assertThat(c.get("k" + i)).as("alive before 80% of ttl").isNotNull();
        clock.addAndGet(4 * SEC + 2); // > 120% of ttl
        for (int i = 0; i < 200; i++) assertThat(c.get("k" + i)).as("gone after 120% of ttl").isNull();
    }

    @Test
    void negativeEntryIsDistinguishableFromMiss() {
        L1Cache c = cache(SEC, 0.0, 10, 1024);
        assertThat(c.get("missing")).isNull();
        assertThat(c.put("missing", null)).isTrue();
        L1Cache.Entry e = c.get("missing");
        assertThat(e).isNotNull();
        assertThat(e.negative()).isTrue();
        assertThat(e.body()).isNull();
    }

    @Test
    void entryBoundRejectsNewKeysButAllowsOverwrite() {
        L1Cache c = cache(SEC, 0.0, 2, 1024);
        assertThat(c.put("a", new byte[1])).isTrue();
        assertThat(c.put("b", new byte[1])).isTrue();
        assertThat(c.put("c", new byte[1])).as("full of live entries").isFalse();
        assertThat(c.entries()).isEqualTo(2);
        assertThat(c.put("a", new byte[2])).as("overwrite of an existing key is allowed").isTrue();
        assertThat(c.bytes()).isEqualTo(3);
    }

    @Test
    void fullCacheSweepsExpiredEntriesToMakeRoom() {
        L1Cache c = cache(SEC, 0.0, 2, 1024);
        c.put("a", new byte[1]);
        c.put("b", new byte[1]);
        clock.addAndGet(2 * SEC);
        assertThat(c.put("c", new byte[1])).isTrue();
        assertThat(c.entries()).isEqualTo(1);
        assertThat(c.get("c")).isNotNull();
    }

    @Test
    void byteBoundIsEnforced() {
        L1Cache c = cache(SEC, 0.0, 100, 10);
        assertThat(c.put("a", new byte[6])).isTrue();
        assertThat(c.put("b", new byte[6])).as("6+6 > 10").isFalse();
        assertThat(c.put("huge", new byte[11])).as("single body above the bound").isFalse();
        assertThat(c.bytes()).isEqualTo(6);
        assertThat(c.put("a", new byte[9])).as("overwrite replaces the old size").isTrue();
        assertThat(c.bytes()).isEqualTo(9);
    }

    @Test
    void zeroTtlDisablesTheCache() {
        L1Cache c = cache(0, 0.0, 10, 1024);
        assertThat(c.enabled()).isFalse();
        assertThat(c.put("k", new byte[1])).isFalse();
        assertThat(c.get("k")).isNull();
    }
}
