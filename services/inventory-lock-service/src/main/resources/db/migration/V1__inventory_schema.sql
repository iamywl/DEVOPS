-- Durable record of confirmed stock movements. Hot-path reserve/release live in Redis (Lua).
CREATE TABLE inventory_item (
    event_id       VARCHAR(64) NOT NULL,
    sku            VARCHAR(64) NOT NULL,
    total_quantity BIGINT      NOT NULL DEFAULT 0 CHECK (total_quantity >= 0),
    sold_quantity  BIGINT      NOT NULL DEFAULT 0 CHECK (sold_quantity >= 0),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (event_id, sku)
);

CREATE TABLE reservation (
    id           UUID PRIMARY KEY,
    event_id     VARCHAR(64) NOT NULL,
    sku          VARCHAR(64) NOT NULL,
    quantity     INTEGER     NOT NULL CHECK (quantity > 0),
    order_id     VARCHAR(64) NOT NULL,
    status       VARCHAR(16) NOT NULL CHECK (status IN ('CONFIRMED', 'RELEASED')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    confirmed_at TIMESTAMPTZ,
    released_at  TIMESTAMPTZ
);
CREATE INDEX idx_reservation_order ON reservation (order_id);

CREATE TABLE processed_events (
    event_id     UUID         NOT NULL,
    consumer     VARCHAR(64)  NOT NULL,
    processed_at TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (event_id, consumer)
);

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
