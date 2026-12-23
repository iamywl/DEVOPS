package com.devops.ticketing.order;

import java.time.Duration;
import java.util.List;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Repository;

/**
 * {@code Idempotency-Key} registry. The PRIMARY KEY on {@code idempotency_key} is the arbiter: of N concurrent
 * requests with the same key exactly one INSERT wins and executes; the others observe the row.
 * All methods except {@link #complete} run in their own autocommit statement so a claim is immediately visible.
 *
 * <p>TS-135: the claim commits with {@code synchronous_commit=off} (this one statement only). It is not acknowledged to
 * anyone, and the next commit of the same order - the payment intent, written BEFORE the charge - is synchronous: WAL is
 * sequential, so waiting for the intent also waits for the claim in front of it. Nothing irreversible can therefore
 * happen while the claim is not yet replicated. A failover inside that gap may lose the claim; {@link #complete}
 * recreates the row, so the finished order is still replayable.
 */
@Repository
public class IdempotencyStore {

    public enum Claim { ACQUIRED, COMPLETED, IN_PROGRESS, MISMATCH }

    public record Stored(Claim claim, int responseStatus, String responseBody) {
        static Stored of(Claim c) { return new Stored(c, 0, null); }
    }

    private final JdbcTemplate jdbc;
    private final OrderProperties props;

    public IdempotencyStore(JdbcTemplate jdbc, OrderProperties props) {
        this.jdbc = jdbc;
        this.props = props;
    }

    public Stored claim(String key, String requestHash) {
        int inserted = jdbc.update(
                "WITH s AS MATERIALIZED (SELECT set_config('synchronous_commit', 'off', true)) "
                        + "INSERT INTO idempotency_keys(idempotency_key, request_hash, status) SELECT ?, ?, 'IN_PROGRESS' FROM s ON CONFLICT DO NOTHING",
                key, requestHash);
        if (inserted == 1) return Stored.of(Claim.ACQUIRED);

        List<Object[]> rows = jdbc.query(
                "SELECT request_hash, status, response_status, response_body FROM idempotency_keys WHERE idempotency_key = ?",
                (rs, i) -> new Object[] {rs.getString(1), rs.getString(2), rs.getInt(3), rs.getString(4)}, key);
        if (rows.isEmpty()) return claim(key, requestHash); // owner released the key between our INSERT and SELECT
        Object[] r = rows.get(0);
        if (!requestHash.equals(((String) r[0]).trim())) return Stored.of(Claim.MISMATCH);
        if ("COMPLETED".equals(r[1])) return new Stored(Claim.COMPLETED, (Integer) r[2], (String) r[3]);

        // IN_PROGRESS: take over only if the owner looks dead (crash) - compare-and-set on locked_at
        int taken = jdbc.update(
                "UPDATE idempotency_keys SET locked_at = now() WHERE idempotency_key = ? AND status = 'IN_PROGRESS' "
                        + "AND locked_at < now() - (? * interval '1 millisecond')",
                key, props.idempotency().staleAfter().toMillis());
        return Stored.of(taken == 1 ? Claim.ACQUIRED : Claim.IN_PROGRESS);
    }

    /** Must run inside the same transaction as the order + outbox rows. */
    public void complete(String key, String requestHash, int status, String body, java.util.UUID orderId) {
        jdbc.update("INSERT INTO idempotency_keys(idempotency_key, request_hash, status, response_status, response_body, order_id, completed_at) "
                + "VALUES (?, ?, 'COMPLETED', ?, ?, ?, now()) ON CONFLICT (idempotency_key) DO UPDATE SET status = 'COMPLETED', "
                + "response_status = EXCLUDED.response_status, response_body = EXCLUDED.response_body, order_id = EXCLUDED.order_id, "
                + "completed_at = EXCLUDED.completed_at", key, requestHash, status, body, orderId);
    }

    /**
     * Transient failure: let the client retry with the same key right away. Once a payment was started the row stays
     * (TS-146): its request hash is what stops a different body from continuing this order's payment.
     */
    public void release(String key, java.util.UUID orderId) {
        int kept = jdbc.update("UPDATE idempotency_keys SET locked_at = 'epoch' WHERE idempotency_key = ? AND status = 'IN_PROGRESS' "
                + "AND EXISTS (SELECT 1 FROM payments WHERE order_id = ?)", key, orderId);
        if (kept == 0) discard(key);
    }

    /** Forget the claim: nothing was started under it, so the key may come back with a corrected body. */
    public void discard(String key) {
        jdbc.update("DELETE FROM idempotency_keys WHERE idempotency_key = ? AND status = 'IN_PROGRESS'", key);
    }

    public Stored load(String key) {
        List<Stored> l = jdbc.query("SELECT status, response_status, response_body FROM idempotency_keys WHERE idempotency_key = ?",
                (rs, i) -> "COMPLETED".equals(rs.getString(1))
                        ? new Stored(Claim.COMPLETED, rs.getInt(2), rs.getString(3)) : Stored.of(Claim.IN_PROGRESS), key);
        return l.isEmpty() ? null : l.get(0);
    }

    @Scheduled(cron = "0 17 * * * *")
    public void purgeOld() {
        Duration d = props.idempotency().retention();
        jdbc.update("DELETE FROM idempotency_keys WHERE status = 'COMPLETED' AND created_at < now() - (? * interval '1 second')", d.toSeconds());
    }
}
