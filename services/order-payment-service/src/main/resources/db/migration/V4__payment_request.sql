-- An interrupted order has no order row yet. The recovery job needs what was ordered (events, seat) and the key to claim
-- before it may touch the payment. Nullable: rows written by the previous version stay without them.
SET LOCAL lock_timeout = '3s';
ALTER TABLE payments ADD COLUMN idempotency_key VARCHAR(128), ADD COLUMN request TEXT;
