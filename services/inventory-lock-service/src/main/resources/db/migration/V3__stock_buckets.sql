-- TS-110: remove the single hot row. Stock is split into K buckets; a confirm takes seats from one bucket
-- (conditional UPDATE ... WHERE sold + q <= capacity, CHECK sold <= capacity) so concurrent confirms lock DIFFERENT rows.
-- sum(capacity) == total stays the hard cap: every bucket enforces its own share.
--
-- Expand step of an expand/contract migration (rolling deploy safe):
--  * the old table is renamed to inventory_item_legacy (dropped by a later V4 once no 0.2.0 pod exists)
--  * a view named inventory_item with the old columns keeps old pods' reads working
--  * an INSTEAD OF UPDATE trigger routes old pods' "sold_quantity = sold_quantity + q" UPDATEs into the buckets
--    (and raises check_violation instead of overselling), so a mixed old/new fleet can never sell a seat twice.
-- Writes to the old table are blocked (reads allowed) while the data is copied, so no old-pod UPDATE is lost.
LOCK TABLE inventory_item IN EXCLUSIVE MODE;

CREATE TABLE inventory_bucket (
    event_id   VARCHAR(64) NOT NULL,
    sku        VARCHAR(64) NOT NULL,
    bucket_no  INTEGER     NOT NULL CHECK (bucket_no >= 0),
    capacity   BIGINT      NOT NULL CHECK (capacity >= 0),
    sold       BIGINT      NOT NULL DEFAULT 0 CHECK (sold >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (event_id, sku, bucket_no),
    CONSTRAINT chk_bucket_sold_le_capacity CHECK (sold <= capacity)
);

-- which buckets a confirmed reservation took its seats from (cancel gives them back to exactly those)
CREATE TABLE reservation_allocation (
    reservation_id UUID    NOT NULL,
    bucket_no      INTEGER NOT NULL,
    quantity       INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (reservation_id, bucket_no)
);

-- Existing rows -> min(16, max(1, capacity)) buckets. Rows that already violate sold <= total (the 2026-12-04
-- failover experiment, or total = 0 rows created by the pre-TS-054 upsert) get capacity = max(total, sold):
-- the bucket CHECK cannot be satisfied otherwise, and such an item is simply "fully sold", never oversold further.
INSERT INTO inventory_bucket (event_id, sku, bucket_no, capacity, sold)
SELECT l.event_id, l.sku, g.n,
       l.cap / l.k + CASE WHEN g.n < l.cap % l.k THEN 1 ELSE 0 END,
       l.sold / l.k + CASE WHEN g.n < l.sold % l.k THEN 1 ELSE 0 END
FROM (SELECT event_id, sku,
             GREATEST(total_quantity, sold_quantity) AS cap,
             sold_quantity AS sold,
             LEAST(16, GREATEST(1, GREATEST(total_quantity, sold_quantity)))::int AS k
      FROM inventory_item) l
CROSS JOIN LATERAL generate_series(0, l.k - 1) AS g(n);

ALTER TABLE inventory_item RENAME TO inventory_item_legacy;

CREATE VIEW inventory_item AS
SELECT event_id, sku,
       sum(capacity)::bigint AS total_quantity,
       sum(sold)::bigint     AS sold_quantity,
       max(updated_at)       AS updated_at
FROM inventory_bucket
GROUP BY event_id, sku;

CREATE FUNCTION inventory_item_view_update() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    remaining bigint := NEW.sold_quantity - OLD.sold_quantity;
    b record;
    take bigint;
BEGIN
    IF remaining > 0 THEN
        FOR b IN SELECT bucket_no, capacity - sold AS free FROM inventory_bucket
                 WHERE event_id = OLD.event_id AND sku = OLD.sku AND sold < capacity
                 ORDER BY bucket_no FOR UPDATE LOOP
            take := LEAST(remaining, b.free);
            UPDATE inventory_bucket SET sold = sold + take, updated_at = now()
             WHERE event_id = OLD.event_id AND sku = OLD.sku AND bucket_no = b.bucket_no;
            remaining := remaining - take;
            EXIT WHEN remaining = 0;
        END LOOP;
    ELSIF remaining < 0 THEN
        remaining := -remaining;
        FOR b IN SELECT bucket_no, sold FROM inventory_bucket
                 WHERE event_id = OLD.event_id AND sku = OLD.sku AND sold > 0
                 ORDER BY bucket_no FOR UPDATE LOOP
            take := LEAST(remaining, b.sold);
            UPDATE inventory_bucket SET sold = sold - take, updated_at = now()
             WHERE event_id = OLD.event_id AND sku = OLD.sku AND bucket_no = b.bucket_no;
            remaining := remaining - take;
            EXIT WHEN remaining = 0;
        END LOOP;
    END IF;
    IF remaining <> 0 THEN
        RAISE EXCEPTION 'inventory_item %/%: sold_quantity change not applicable (sold + q > total, or sold < 0)', OLD.event_id, OLD.sku
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER inventory_item_view_update INSTEAD OF UPDATE ON inventory_item
    FOR EACH ROW EXECUTE FUNCTION inventory_item_view_update();
