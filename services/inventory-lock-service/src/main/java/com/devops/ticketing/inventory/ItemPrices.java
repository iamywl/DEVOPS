package com.devops.ticketing.inventory;

import com.devops.ticketing.common.web.ApiException;
import java.math.BigDecimal;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

/**
 * Authoritative unit prices (known-limitations 12). Known prices are cached per pod for a few seconds so the reserve hot
 * path stays free of PostgreSQL round trips; a price change therefore reaches the other pods within {@link #TTL_NANOS}.
 * A missing price is never cached, so an item becomes orderable as soon as its price is loaded.
 */
@Component
public class ItemPrices {
    static final String CURRENCY = "KRW";
    private static final long TTL_NANOS = 5_000_000_000L;

    private record Cached(BigDecimal price, long loadedAt) {}

    private final JdbcTemplate jdbc;
    private final Map<List<String>, Cached> cache = new ConcurrentHashMap<>();

    public ItemPrices(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    /** Runs inside the caller's transaction; call {@link #evict} after the commit. */
    void save(String eventId, String sku, BigDecimal unitPrice) {
        jdbc.update("INSERT INTO item_price(event_id, sku, unit_price) VALUES (?,?,?) "
                + "ON CONFLICT (event_id, sku) DO UPDATE SET unit_price = EXCLUDED.unit_price, updated_at = now()", eventId, sku, unitPrice);
    }

    void evict(String eventId, String sku) {
        cache.remove(List.of(eventId, sku));
    }

    /** Throws 422 unless {@code amount} is exactly unit price x quantity in KRW. An item without a price is refused (fail closed). */
    void requireExact(String eventId, String sku, int quantity, BigDecimal amount, String currency) {
        BigDecimal unit = find(eventId, sku);
        if (unit == null) {
            throw new ApiException(HttpStatus.UNPROCESSABLE_CONTENT, "PRICE_NOT_SET", "no price loaded for " + eventId + "/" + sku);
        }
        if (!CURRENCY.equals(currency) || unit.multiply(BigDecimal.valueOf(quantity)).compareTo(amount) != 0) {
            throw new ApiException(HttpStatus.UNPROCESSABLE_CONTENT, "PRICE_MISMATCH",
                    "amount does not match the price of " + quantity + " x " + eventId + "/" + sku);
        }
    }

    private BigDecimal find(String eventId, String sku) {
        List<String> key = List.of(eventId, sku);
        Cached c = cache.get(key);
        if (c != null && System.nanoTime() - c.loadedAt() < TTL_NANOS) return c.price();
        long now = System.nanoTime();
        List<BigDecimal> rows = jdbc.queryForList("SELECT unit_price FROM item_price WHERE event_id = ? AND sku = ?", BigDecimal.class, eventId, sku);
        if (rows.isEmpty()) {
            cache.remove(key);
            return null;
        }
        cache.put(key, new Cached(rows.get(0), now));
        return rows.get(0);
    }
}
