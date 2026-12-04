CREATE TABLE orders (
    id             UUID PRIMARY KEY,
    event_id       VARCHAR(64)    NOT NULL,
    sku            VARCHAR(64)    NOT NULL,
    quantity       INTEGER        NOT NULL CHECK (quantity > 0),
    amount         NUMERIC(19, 2) NOT NULL CHECK (amount >= 0),
    currency       CHAR(3)        NOT NULL,
    user_id        VARCHAR(64)    NOT NULL,
    status         VARCHAR(20)    NOT NULL CHECK (status IN ('PAID', 'PAYMENT_FAILED', 'SOLD_OUT')),
    reservation_id UUID,
    failure_reason VARCHAR(100),
    idempotency_key VARCHAR(128)  NOT NULL UNIQUE,
    created_at     TIMESTAMPTZ    NOT NULL DEFAULT now()
);
CREATE INDEX idx_orders_event_status ON orders (event_id, status);

-- exactly one payment row per order (unique order_id) => no duplicate charge even if the flow is retried
CREATE TABLE payments (
    id          BIGSERIAL PRIMARY KEY,
    order_id    UUID           NOT NULL UNIQUE,
    amount      NUMERIC(19, 2) NOT NULL,
    status      VARCHAR(16)    NOT NULL CHECK (status IN ('INITIATED', 'SUCCEEDED', 'FAILED', 'REFUNDED')),
    gateway_ref VARCHAR(100),
    failure_reason VARCHAR(100),
    created_at  TIMESTAMPTZ    NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ    NOT NULL DEFAULT now()
);

CREATE TABLE idempotency_keys (
    idempotency_key VARCHAR(128) PRIMARY KEY,           -- the unique index that makes "one execution per key" true
    request_hash    CHAR(64)     NOT NULL,
    status          VARCHAR(16)  NOT NULL CHECK (status IN ('IN_PROGRESS', 'COMPLETED')),
    response_status INTEGER,
    response_body   TEXT,
    order_id        UUID,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    locked_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    completed_at    TIMESTAMPTZ
);
CREATE INDEX idx_idem_created ON idempotency_keys (created_at);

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
