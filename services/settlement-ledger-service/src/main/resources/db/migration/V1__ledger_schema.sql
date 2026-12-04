-- ============================================================================
-- Double-entry ledger. Money is NUMERIC(19,2); every journal entry must have
-- SUM(debit) = SUM(credit) = journal_entry.total_amount, enforced by the DB at COMMIT.
-- ============================================================================
CREATE TABLE account (
    code VARCHAR(16)  PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    type VARCHAR(12)  NOT NULL CHECK (type IN ('ASSET', 'LIABILITY', 'EQUITY', 'REVENUE', 'EXPENSE'))
);
INSERT INTO account(code, name, type) VALUES
    ('1100', 'PG clearing receivable', 'ASSET'),
    ('4000', 'Ticket sales revenue',   'REVENUE'),
    ('4100', 'Platform fee revenue',   'REVENUE');

CREATE TABLE journal_entry (
    id           UUID PRIMARY KEY,
    event_id     UUID           NOT NULL UNIQUE,      -- source order.paid event (dedup + audit)
    order_id     VARCHAR(64)    NOT NULL UNIQUE,      -- exactly one journal per paid order
    entry_date   DATE           NOT NULL,
    currency     CHAR(3)        NOT NULL,
    total_amount NUMERIC(19, 2) NOT NULL CHECK (total_amount > 0),
    description  VARCHAR(200),
    created_at   TIMESTAMPTZ    NOT NULL DEFAULT now()
);

-- Postings are range-partitioned by month on posting_date (the partition key must be part of the PK).
CREATE TABLE ledger_posting (
    id               BIGINT GENERATED ALWAYS AS IDENTITY,
    journal_entry_id UUID           NOT NULL REFERENCES journal_entry (id),
    order_id         VARCHAR(64)    NOT NULL,
    account_code     VARCHAR(16)    NOT NULL REFERENCES account (code),
    direction        CHAR(1)        NOT NULL CHECK (direction IN ('D', 'C')),
    amount           NUMERIC(19, 2) NOT NULL CHECK (amount > 0),
    posting_date     DATE           NOT NULL,
    created_at       TIMESTAMPTZ    NOT NULL DEFAULT now(),
    PRIMARY KEY (id, posting_date)
) PARTITION BY RANGE (posting_date);

CREATE INDEX idx_posting_journal ON ledger_posting (journal_entry_id, posting_date);
CREATE INDEX idx_posting_order ON ledger_posting (order_id, posting_date);
CREATE INDEX idx_posting_account_date ON ledger_posting (account_code, posting_date);

-- Creates the monthly partition containing p_date if it does not exist yet (idempotent, concurrency-safe).
CREATE OR REPLACE FUNCTION ensure_ledger_partition(p_date DATE) RETURNS TEXT
LANGUAGE plpgsql AS
$$
DECLARE
    start_d DATE := date_trunc('month', p_date)::date;
    end_d   DATE := (date_trunc('month', p_date) + interval '1 month')::date;
    part    TEXT := 'ledger_posting_' || to_char(date_trunc('month', p_date), 'YYYYMM');
BEGIN
    IF to_regclass(part) IS NULL THEN
        PERFORM pg_advisory_xact_lock(hashtext('ensure_ledger_partition'));
        IF to_regclass(part) IS NULL THEN
            EXECUTE format('CREATE TABLE %I PARTITION OF ledger_posting FOR VALUES FROM (%L) TO (%L)', part, start_d, end_d);
        END IF;
    END IF;
    RETURN part;
END
$$;

-- Deferred check at COMMIT: the journal (inserted in the same TX as its postings) must balance.
CREATE OR REPLACE FUNCTION assert_journal_balanced() RETURNS trigger
LANGUAGE plpgsql AS
$$
DECLARE
    d NUMERIC;
    c NUMERIC;
    n INTEGER;
BEGIN
    SELECT COALESCE(SUM(amount) FILTER (WHERE direction = 'D'), 0),
           COALESCE(SUM(amount) FILTER (WHERE direction = 'C'), 0),
           COUNT(*)
      INTO d, c, n
      FROM ledger_posting
     WHERE journal_entry_id = NEW.id AND posting_date = NEW.entry_date;
    IF n < 2 OR d <> c OR d <> NEW.total_amount THEN
        RAISE EXCEPTION 'journal % is not balanced: debit=% credit=% total=% lines=%', NEW.id, d, c, NEW.total_amount, n
            USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END
$$;

CREATE CONSTRAINT TRIGGER trg_journal_balanced
    AFTER INSERT ON journal_entry
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION assert_journal_balanced();

-- Append-only: posted lines are never changed; corrections are new (reversing) journals.
CREATE OR REPLACE FUNCTION ledger_append_only() RETURNS trigger
LANGUAGE plpgsql AS
$$
BEGIN
    RAISE EXCEPTION 'ledger is append-only (% on %)', TG_OP, TG_TABLE_NAME USING ERRCODE = '23514';
END
$$;

CREATE TRIGGER trg_posting_append_only
    BEFORE UPDATE OR DELETE ON ledger_posting
    FOR EACH ROW EXECUTE FUNCTION ledger_append_only();

CREATE TRIGGER trg_journal_append_only
    BEFORE UPDATE OR DELETE ON journal_entry
    FOR EACH ROW EXECUTE FUNCTION ledger_append_only();

-- Event-fed projection of paid orders: the "other side" of the reconciliation.
CREATE TABLE order_paid_projection (
    order_id   VARCHAR(64)    PRIMARY KEY,
    event_id   UUID           NOT NULL UNIQUE,
    amount     NUMERIC(19, 2) NOT NULL CHECK (amount > 0),
    currency   CHAR(3)        NOT NULL,
    paid_at    TIMESTAMPTZ    NOT NULL,
    paid_date  DATE           NOT NULL,
    created_at TIMESTAMPTZ    NOT NULL DEFAULT now()
);
CREATE INDEX idx_projection_paid_date ON order_paid_projection (paid_date);

CREATE TABLE processed_events (
    event_id     UUID        NOT NULL,
    consumer     VARCHAR(64) NOT NULL,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (event_id, consumer)
);

CREATE TABLE reconciliation_run (
    id                    BIGSERIAL PRIMARY KEY,
    business_date         DATE           NOT NULL,
    status                VARCHAR(12)    NOT NULL CHECK (status IN ('MATCHED', 'MISMATCH')),
    order_count           INTEGER        NOT NULL,
    projection_total      NUMERIC(19, 2) NOT NULL,
    ledger_debit_total    NUMERIC(19, 2) NOT NULL,
    ledger_credit_total   NUMERIC(19, 2) NOT NULL,
    mismatch_count        INTEGER        NOT NULL,
    details               JSONB,
    created_at            TIMESTAMPTZ    NOT NULL DEFAULT now()
);
CREATE INDEX idx_recon_date ON reconciliation_run (business_date, created_at DESC);

CREATE TABLE outbox (
    id           BIGSERIAL PRIMARY KEY,
    event_id     UUID         NOT NULL UNIQUE,
    topic        VARCHAR(128) NOT NULL,
    aggregate_id VARCHAR(128) NOT NULL,
    payload      TEXT         NOT NULL,
    traceparent  VARCHAR(64),
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    sent_at      TIMESTAMPTZ
);
CREATE INDEX idx_outbox_unsent ON outbox (id) WHERE sent_at IS NULL;
