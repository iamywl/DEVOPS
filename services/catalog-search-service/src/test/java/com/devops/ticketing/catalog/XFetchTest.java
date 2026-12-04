package com.devops.ticketing.catalog;

import static org.assertj.core.api.Assertions.assertThat;

import com.devops.ticketing.catalog.cache.XFetch;
import java.util.Random;
import org.junit.jupiter.api.Test;

class XFetchTest {
    @Test
    void neverRefreshesFarFromExpiryWithCheapRecompute() {
        long now = 1_000_000;
        // 60s left, 5ms recompute: even rand ~ 0 (ln = -745) advances now by only ~3.7s
        assertThat(XFetch.shouldRefreshEarly(now, now + 60_000, 5, 1.0, Double.MIN_VALUE)).isFalse();
    }

    @Test
    void alwaysRefreshesAtOrAfterExpiry() {
        long now = 1_000_000;
        assertThat(XFetch.shouldRefreshEarly(now, now, 1, 1.0, 1.0)).isTrue();
        assertThat(XFetch.shouldRefreshEarly(now, now - 1, 1, 1.0, 1.0)).isTrue();
    }

    @Test
    void zeroRandomIsSafe() {
        assertThat(XFetch.shouldRefreshEarly(0, 10, 100, 1.0, 0.0)).isTrue(); // would be -Infinity without the guard
    }

    @Test
    void refreshProbabilityRisesAsExpiryApproaches() {
        long expiry = 100_000;
        long delta = 2_000; // expensive recompute
        double far = rate(expiry - 30_000, expiry, delta);
        double near = rate(expiry - 3_000, expiry, delta);
        double veryNear = rate(expiry - 200, expiry, delta);
        assertThat(far).isLessThan(near);
        assertThat(near).isLessThan(veryNear);
        assertThat(veryNear).isGreaterThan(0.8);
        assertThat(far).isLessThan(0.01);
    }

    @Test
    void largerBetaRefreshesEarlier() {
        Random rnd = new Random(42);
        int low = 0, high = 0;
        for (int i = 0; i < 20_000; i++) {
            double r = 1.0 - rnd.nextDouble();
            if (XFetch.shouldRefreshEarly(90_000, 100_000, 1_000, 0.5, r)) low++;
            if (XFetch.shouldRefreshEarly(90_000, 100_000, 1_000, 2.0, r)) high++;
        }
        assertThat(high).isGreaterThan(low);
    }

    private static double rate(long now, long expiry, long delta) {
        Random rnd = new Random(7);
        int hits = 0;
        int n = 20_000;
        for (int i = 0; i < n; i++) {
            if (XFetch.shouldRefreshEarly(now, expiry, delta, 1.0, 1.0 - rnd.nextDouble())) hits++;
        }
        return hits / (double) n;
    }
}
