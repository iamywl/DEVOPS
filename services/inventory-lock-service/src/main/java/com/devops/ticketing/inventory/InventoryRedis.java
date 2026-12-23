package com.devops.ticketing.inventory;

import java.util.List;
import org.springframework.core.io.ClassPathResource;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.stereotype.Component;

/**
 * Thin wrapper around the Lua scripts. Each script is one atomic Redis step; no multi-command
 * read-modify-write ever happens client-side. Key layout: docs/platform-contract.md section 6.
 */
@Component
public class InventoryRedis {
    public static final String EXPIRY_ZSET = "resv:expiry";

    public record Result(long code, String detail, long expiresAt) {
        public boolean is(long c) { return code == c; }
    }

    private final StringRedisTemplate redis;
    private final DefaultRedisScript<List> reserve = script("lua/reserve.lua");
    private final DefaultRedisScript<List> confirm = script("lua/confirm.lua");
    private final DefaultRedisScript<List> release = script("lua/release.lua");
    private final DefaultRedisScript<List> sweep = script("lua/sweep.lua");
    private final DefaultRedisScript<List> cancel = script("lua/cancel.lua");
    private final DefaultRedisScript<List> rebuild = script("lua/rebuild.lua");
    private final DefaultRedisScript<Long> settle = longScript("lua/settle.lua");

    /** previous counter (-1 when the key did not exist), target after the rebuild, live holds subtracted. */
    public record Rebuilt(long previous, long target, long live, boolean raised) {}

    public InventoryRedis(StringRedisTemplate redis) {
        this.redis = redis;
    }

    @SuppressWarnings("rawtypes")
    private static DefaultRedisScript<List> script(String path) {
        DefaultRedisScript<List> s = new DefaultRedisScript<>();
        s.setLocation(new ClassPathResource(path));
        s.setResultType(List.class);
        return s;
    }

    private static DefaultRedisScript<Long> longScript(String path) {
        DefaultRedisScript<Long> s = new DefaultRedisScript<>();
        s.setLocation(new ClassPathResource(path));
        s.setResultType(Long.class);
        return s;
    }

    /** ZSET members (id|stockKey|qty) whose hold deadline has passed but which the sweeper has not reclaimed yet. */
    public List<String> dueHolds(int limit) {
        var set = redis.opsForZSet().rangeByScore(EXPIRY_ZSET, Double.NEGATIVE_INFINITY, System.currentTimeMillis(), 0, limit);
        return set == null ? List.of() : List.copyOf(set);
    }

    /** @return true when the hold was settled as CONFIRMED (the seat stays sold). */
    public boolean settleConfirmed(String member, long retentionSeconds) {
        Long r = redis.execute(settle, List.of(EXPIRY_ZSET), member, "resv:", Long.toString(retentionSeconds));
        return r != null && r == 1L;
    }

    public static String stockKey(String eventId, String sku) { return "stock:" + eventId + ":" + sku; }
    public static String resvKey(String reservationId) { return "resv:" + reservationId; }

    public void loadStock(String eventId, String sku, long quantity) {
        redis.opsForValue().set(stockKey(eventId, sku), Long.toString(quantity));
    }

    public Long availableStock(String eventId, String sku) {
        String v = redis.opsForValue().get(stockKey(eventId, sku));
        return v == null ? null : Long.parseLong(v);
    }

    public Result reserve(String reservationId, String eventId, String sku, String orderId, int qty,
                          long holdSeconds, long graceSeconds) {
        List<?> r = redis.execute(reserve, List.of(stockKey(eventId, sku), resvKey(reservationId), EXPIRY_ZSET),
                Integer.toString(qty), Long.toString(holdSeconds), Long.toString(graceSeconds),
                reservationId, eventId, sku, orderId);
        return new Result(((Number) r.get(0)).longValue(), null, ((Number) r.get(1)).longValue());
    }

    public Result confirm(String reservationId, long retentionSeconds) {
        return parse(redis.execute(confirm, List.of(resvKey(reservationId), EXPIRY_ZSET), Long.toString(retentionSeconds)));
    }

    /** Sets the remaining lifetime of a reservation hash (no-op when it is gone). */
    public void expireReservation(String reservationId, java.time.Duration ttl) {
        redis.expire(resvKey(reservationId), ttl);
    }

    public Result release(String reservationId, String newStatus) {
        return parse(redis.execute(release, List.of(resvKey(reservationId), EXPIRY_ZSET), newStatus));
    }

    /** Cancels a CONFIRMED hold. {@code restoreStock=false} for a capacity rejection (the seat is truly gone). */
    public Result cancelConfirmed(String reservationId, boolean restoreStock, String newStatus) {
        return parse(redis.execute(cancel, List.of(resvKey(reservationId)), restoreStock ? "1" : "0", newStatus));
    }

    /** Holds still in the expiry ZSET for one stock key: {@code id -> member}. */
    public java.util.Map<String, String> holdMembers(String eventId, String sku) {
        String key = stockKey(eventId, sku);
        var all = redis.opsForZSet().range(EXPIRY_ZSET, 0, -1);
        java.util.Map<String, String> out = new java.util.HashMap<>();
        if (all == null) return out;
        for (String m : all) {
            String[] p = m.split("\\|");
            if (p.length == 3 && p[1].equals(key)) out.put(p[0], m);
        }
        return out;
    }

    /**
     * @param mode {@code force} | {@code clamp} | {@code raise}
     * @param expectedTarget only for {@code raise}: the target seen on the previous pass (else -1)
     * @param soldInPg ids of ZSET holds that PostgreSQL already has as CONFIRMED (not live holds, see rebuild.lua)
     */
    public Rebuilt rebuild(String eventId, String sku, long total, long sold, String mode, long expectedTarget,
                           java.util.Collection<String> soldInPg) {
        Object[] args = new Object[4 + soldInPg.size()];
        args[0] = Long.toString(total);
        args[1] = Long.toString(sold);
        args[2] = mode;
        args[3] = Long.toString(expectedTarget);
        int i = 4;
        for (String id : soldInPg) args[i++] = id;
        List<?> r = redis.execute(rebuild, List.of(stockKey(eventId, sku), EXPIRY_ZSET), args);
        return new Rebuilt(((Number) r.get(0)).longValue(), ((Number) r.get(1)).longValue(), ((Number) r.get(2)).longValue(),
                ((Number) r.get(3)).longValue() == 1L);
    }

    /** Adds back to the counter only if it exists (used when the hold hash is gone but PG says it was sold). */
    public void restoreIfPresent(String eventId, String sku, long qty) {
        String key = stockKey(eventId, sku);
        if (Boolean.TRUE.equals(redis.hasKey(key))) redis.opsForValue().increment(key, qty);
    }

    /** Restores exactly these expired holds (ZREM-gated). The caller has already excluded the ones PostgreSQL says were sold. */
    @SuppressWarnings("unchecked")
    public List<String> sweep(List<String> members) {
        if (members.isEmpty()) return List.of();
        Object[] args = new Object[members.size() + 1];
        args[0] = "resv:";
        for (int i = 0; i < members.size(); i++) args[i + 1] = members.get(i);
        return (List<String>) redis.execute(sweep, List.of(EXPIRY_ZSET), args);
    }

    public java.util.Map<Object, Object> reservation(String reservationId) {
        return redis.opsForHash().entries(resvKey(reservationId));
    }

    private static Result parse(List<?> r) {
        return new Result(((Number) r.get(0)).longValue(), r.size() > 1 ? String.valueOf(r.get(1)) : null, 0);
    }
}
