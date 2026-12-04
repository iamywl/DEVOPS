package com.devops.ticketing.catalog.cache;

/**
 * Probabilistic early expiration ("XFetch", Vattani et al., VLDB 2015).
 * A reader recomputes early when {@code now - delta * beta * ln(rand) >= expiry}: the more expensive the
 * recomputation (delta) and the closer to expiry, the likelier a single reader refreshes BEFORE the key
 * expires, so the herd never sees a miss.
 */
public final class XFetch {
    private XFetch() {}

    /**
     * @param nowMs    current time
     * @param expiryMs logical expiry of the cached value
     * @param deltaMs  time the last recomputation took
     * @param beta     aggressiveness (1.0 = paper default)
     * @param rand     uniform random in (0, 1]
     */
    public static boolean shouldRefreshEarly(long nowMs, long expiryMs, long deltaMs, double beta, double rand) {
        double r = Math.max(rand, Double.MIN_NORMAL);
        return nowMs - deltaMs * beta * Math.log(r) >= expiryMs;
    }
}
