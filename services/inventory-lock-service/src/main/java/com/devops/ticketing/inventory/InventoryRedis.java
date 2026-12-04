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

    public Result release(String reservationId, String newStatus) {
        return parse(redis.execute(release, List.of(resvKey(reservationId), EXPIRY_ZSET), newStatus));
    }

    @SuppressWarnings("unchecked")
    public List<String> sweep(int batch) {
        return (List<String>) redis.execute(sweep, List.of(EXPIRY_ZSET), Integer.toString(batch), "resv:");
    }

    public java.util.Map<Object, Object> reservation(String reservationId) {
        return redis.opsForHash().entries(resvKey(reservationId));
    }

    private static Result parse(List<?> r) {
        return new Result(((Number) r.get(0)).longValue(), r.size() > 1 ? String.valueOf(r.get(1)) : null, 0);
    }
}
