-- TS-146: REFUNDING is committed BEFORE the provider is asked to cancel, so a crash in between is resumed by the retry
-- instead of turning a refunded order into PAID. NOT VALID keeps the exclusive lock short; V3 validates.
SET LOCAL lock_timeout = '3s'; -- fail and restart rather than queue every payment behind a long reader
ALTER TABLE payments DROP CONSTRAINT payments_status_check;
ALTER TABLE payments ADD CONSTRAINT payments_status_check
    CHECK (status IN ('INITIATED', 'SUCCEEDED', 'FAILED', 'REFUNDING', 'REFUNDED')) NOT VALID;

-- During a rolling deploy or rollback the previous version settles payments without looking at the current status.
-- Refuse to leave the refund path: its transaction rolls back (HTTP 500) and a retry on this version finishes the refund.
CREATE FUNCTION payments_refund_is_final() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'payment of order % is % and cannot become %', OLD.order_id, OLD.status, NEW.status;
END $$;
CREATE TRIGGER trg_payments_refund_is_final BEFORE UPDATE OF status ON payments FOR EACH ROW
    WHEN ((OLD.status = 'REFUNDING' AND NEW.status NOT IN ('REFUNDING', 'REFUNDED'))
       OR (OLD.status = 'REFUNDED' AND NEW.status <> 'REFUNDED'))
    EXECUTE FUNCTION payments_refund_is_final();
