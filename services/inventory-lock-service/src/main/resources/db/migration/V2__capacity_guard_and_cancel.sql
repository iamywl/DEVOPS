-- TS-054 / limit 2: PostgreSQL is the authority for "how many seats exist". Redis stock is only a fast counter;
-- after a Redis failover it can be larger than reality. The confirm path therefore does a conditional UPDATE
-- (sold + qty <= total) and this CHECK is the last line of defence if any other code path forgets the condition.
-- NOT VALID: rows written before this migration (e.g. total_quantity = 0 rows created by the old confirm upsert,
-- or sold > total left by the 2026-12-04 failover experiment) are not rejected retroactively; every new write is checked.
ALTER TABLE inventory_item
    ADD CONSTRAINT chk_inventory_sold_le_total CHECK (sold_quantity <= total_quantity) NOT VALID;

-- TS-053 / limit 5: a confirmed reservation whose payment was refunded must be cancellable.
ALTER TABLE reservation DROP CONSTRAINT reservation_status_check;
ALTER TABLE reservation
    ADD CONSTRAINT reservation_status_check CHECK (status IN ('CONFIRMED', 'RELEASED', 'CANCELLED'));
