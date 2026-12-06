package com.devops.ticketing.inventory;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ThreadLocalRandom;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

/**
 * PostgreSQL side of the stock authority, split into K buckets so confirms do not queue on one row (TS-110).
 *
 * <p>Invariant: for every bucket {@code 0 <= sold <= capacity} (CHECK), and {@code sum(capacity) == total}; therefore
 * {@code sum(sold) <= total} no matter what the callers do. All methods must run inside the caller's transaction.
 *
 * <p>Lock discipline (no deadlocks, TS-112): the fast path never waits; the waiting path is a single-row conditional
 * UPDATE (waits for one row, locks no other); the callers retry a deadlock victim (40P01) a bounded number of times; every path that locks several buckets (split allocation, cancel) locks in ascending
 * {@code bucket_no} order.
 */
@Component
public class StockBuckets {

    private static final String PICK_TAIL = "capacity - sold >= ? ORDER BY (bucket_no + ?) % ? LIMIT 1 FOR UPDATE";
    private static final String UPDATE_PICKED = ") UPDATE inventory_bucket b SET sold = b.sold + ?, updated_at = now() "
            + "FROM pick WHERE b.event_id = ? AND b.sku = ? AND b.bucket_no = pick.bucket_no RETURNING b.bucket_no";

    private final JdbcTemplate jdbc;
    private final int maxBuckets;

    public StockBuckets(JdbcTemplate jdbc, InventoryProperties props) {
        this.jdbc = jdbc;
        this.maxBuckets = props.buckets();
    }

    /** One bucket per row: {@code (bucket_no, quantity)} the reservation took. Empty when the stock cannot cover {@code qty}. */
    public List<int[]> allocate(String eventId, String sku, int qty) {
        int rot = ThreadLocalRandom.current().nextInt(maxBuckets);
        // 1) fast: a bucket with room that nobody else has locked right now
        Integer b = pick(eventId, sku, qty, rot);
        if (b != null) return List.of(new int[] {b, qty});
        // 2) every bucket with room is locked: wait for ONE of them (we hold no lock, so waiting cannot deadlock).
        //    Row-lock rechecks can drop the picked row, so retry while a plain snapshot still shows a bucket with room.
        for (int attempt = 0; attempt < 3; attempt++) {
            Map<String, Object> s = jdbc.queryForMap("SELECT COALESCE(sum(capacity - sold), 0) AS free, COALESCE(max(capacity - sold), 0) AS best "
                    + "FROM inventory_bucket WHERE event_id = ? AND sku = ?", eventId, sku);
            if (((Number) s.get("free")).longValue() < qty) return List.of(); // not enough seats anywhere (snapshot)
            if (((Number) s.get("best")).longValue() < qty) break;           // seats exist, but split over buckets
            b = waitForOne(eventId, sku, qty, rot);
            if (b != null) return List.of(new int[] {b, qty});
        }
        // 3) rare: the quantity does not fit one bucket (or lock rechecks kept failing). Lock all buckets in order and decide exactly.
        List<Map<String, Object>> all = jdbc.queryForList("SELECT bucket_no, capacity - sold AS free FROM inventory_bucket "
                + "WHERE event_id = ? AND sku = ? ORDER BY bucket_no FOR UPDATE", eventId, sku);
        long free = 0;
        for (Map<String, Object> r : all) free += ((Number) r.get("free")).longValue();
        if (free < qty) return List.of();
        List<int[]> taken = new ArrayList<>();
        int remaining = qty;
        for (Map<String, Object> r : all) {
            int take = (int) Math.min(remaining, ((Number) r.get("free")).longValue());
            if (take <= 0) continue;
            int no = ((Number) r.get("bucket_no")).intValue();
            jdbc.update("UPDATE inventory_bucket SET sold = sold + ?, updated_at = now() WHERE event_id = ? AND sku = ? AND bucket_no = ?",
                    take, eventId, sku, no);
            taken.add(new int[] {no, take});
            remaining -= take;
            if (remaining == 0) break;
        }
        return taken;
    }

    /**
     * Waiting path (TS-112). Picks a candidate WITHOUT locking, then claims it with ONE conditional single-row UPDATE
     * ({@code capacity - sold >= ?} is re-evaluated by PostgreSQL after the lock wait). A statement therefore waits for
     * at most one row and never holds a second one. The former {@code ORDER BY rotation LIMIT 1 FOR UPDATE} locked
     * every row it examined in a per-caller rotated order and kept the ones whose recheck then failed, so two callers
     * could each hold one bucket while waiting for the other's: a deadlock cycle.
     */
    private Integer waitForOne(String eventId, String sku, int qty, int rot) {
        List<Integer> cand = jdbc.queryForList("SELECT bucket_no FROM inventory_bucket WHERE event_id = ? AND sku = ? AND capacity - sold >= ? "
                + "ORDER BY (bucket_no + ?) % ? LIMIT 1", Integer.class, eventId, sku, qty, rot, maxBuckets);
        if (cand.isEmpty()) return null;
        List<Integer> r = jdbc.queryForList("UPDATE inventory_bucket SET sold = sold + ?, updated_at = now() "
                + "WHERE event_id = ? AND sku = ? AND bucket_no = ? AND capacity - sold >= ? RETURNING bucket_no",
                Integer.class, qty, eventId, sku, cand.get(0), qty);
        return r.isEmpty() ? null : r.get(0);
    }

    private Integer pick(String eventId, String sku, int qty, int rot) {
        String sql = "WITH pick AS MATERIALIZED (SELECT bucket_no FROM inventory_bucket WHERE event_id = ? AND sku = ? AND "
                + PICK_TAIL + " SKIP LOCKED" + UPDATE_PICKED;
        List<Integer> r = jdbc.queryForList(sql, Integer.class, eventId, sku, qty, rot, maxBuckets, qty, eventId, sku);
        return r.isEmpty() ? null : r.get(0);
    }

    /** Gives {@code qty} seats back to the buckets the reservation took them from (greedy from sold>0 buckets for pre-bucket sales). */
    public void giveBack(String reservationId, String eventId, String sku, int qty) {
        List<Map<String, Object>> alloc = jdbc.queryForList(
                "SELECT bucket_no, quantity FROM reservation_allocation WHERE reservation_id = ?::uuid ORDER BY bucket_no", reservationId);
        int remaining = qty;
        for (Map<String, Object> a : alloc) {
            int q = ((Number) a.get("quantity")).intValue();
            int no = ((Number) a.get("bucket_no")).intValue();
            int n = jdbc.update("UPDATE inventory_bucket SET sold = sold - ?, updated_at = now() WHERE event_id = ? AND sku = ? AND bucket_no = ? AND sold >= ?",
                    q, eventId, sku, no, q);
            if (n == 1) remaining -= q;
        }
        if (remaining > 0) { // legacy sale without allocation rows: take it back from wherever sold > 0 (ascending lock order)
            List<Map<String, Object>> rows = jdbc.queryForList("SELECT bucket_no, sold FROM inventory_bucket WHERE event_id = ? AND sku = ? AND sold > 0 ORDER BY bucket_no FOR UPDATE", eventId, sku);
            for (Map<String, Object> r : rows) {
                int take = (int) Math.min(remaining, ((Number) r.get("sold")).longValue());
                jdbc.update("UPDATE inventory_bucket SET sold = sold - ?, updated_at = now() WHERE event_id = ? AND sku = ? AND bucket_no = ?",
                        take, eventId, sku, ((Number) r.get("bucket_no")).intValue());
                remaining -= take;
                if (remaining == 0) break;
            }
        }
    }

    public void recordAllocation(String reservationId, List<int[]> taken) {
        for (int[] t : taken) {
            jdbc.update("INSERT INTO reservation_allocation(reservation_id, bucket_no, quantity) VALUES (?::uuid,?,?) ON CONFLICT DO NOTHING",
                    reservationId, t[0], t[1]);
        }
    }

    /** (Re)creates the buckets of an item: sold = 0, sum(capacity) = total. */
    public void load(String eventId, String sku, long total) {
        jdbc.update("DELETE FROM inventory_bucket WHERE event_id = ? AND sku = ?", eventId, sku);
        int k = (int) Math.min(maxBuckets, Math.max(1, total));
        jdbc.update("INSERT INTO inventory_bucket(event_id, sku, bucket_no, capacity, sold) "
                        + "SELECT ?, ?, n, ?::bigint / ? + CASE WHEN n < ?::bigint % ? THEN 1 ELSE 0 END, 0 FROM generate_series(0, ? - 1) n",
                eventId, sku, total, k, total, k, k);
    }

    /** {@code {total, sold}} of the item, or null when it has no buckets. */
    public long[] totals(String eventId, String sku) {
        var rows = jdbc.queryForList("SELECT sum(capacity) AS total, sum(sold) AS sold FROM inventory_bucket WHERE event_id = ? AND sku = ? HAVING count(*) > 0", eventId, sku);
        if (rows.isEmpty()) return null;
        return new long[] {((Number) rows.get(0).get("total")).longValue(), ((Number) rows.get(0).get("sold")).longValue()};
    }
}
