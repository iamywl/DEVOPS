CREATE TABLE audit_log (
    id              BIGSERIAL PRIMARY KEY,
    event_id        UUID         NOT NULL UNIQUE,        -- idempotency: a redelivered event cannot be audited twice
    event_type      VARCHAR(64)  NOT NULL,
    aggregate_id    VARCHAR(128) NOT NULL,
    topic           VARCHAR(128) NOT NULL,
    kafka_partition INTEGER,
    kafka_offset    BIGINT,
    trace_id        VARCHAR(32),
    payload         JSONB        NOT NULL,
    occurred_at     TIMESTAMPTZ  NOT NULL,
    received_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX idx_audit_aggregate ON audit_log (aggregate_id);
CREATE INDEX idx_audit_type_time ON audit_log (event_type, occurred_at);

CREATE TABLE notification_log (
    id         BIGSERIAL PRIMARY KEY,
    event_id   UUID         NOT NULL,
    channel    VARCHAR(16)  NOT NULL,
    recipient  VARCHAR(128) NOT NULL,
    subject    VARCHAR(200) NOT NULL,
    status     VARCHAR(16)  NOT NULL,
    created_at TIMESTAMPTZ  NOT NULL DEFAULT now(),
    UNIQUE (event_id, channel)
);
