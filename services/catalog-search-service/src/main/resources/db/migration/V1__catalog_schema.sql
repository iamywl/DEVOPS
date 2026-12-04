CREATE TABLE event (
    id          VARCHAR(64)  PRIMARY KEY,
    title       VARCHAR(200) NOT NULL,
    venue       VARCHAR(200) NOT NULL,
    starts_at   TIMESTAMPTZ  NOT NULL,
    status      VARCHAR(16)  NOT NULL DEFAULT 'ON_SALE' CHECK (status IN ('UPCOMING', 'ON_SALE', 'SOLD_OUT', 'CLOSED')),
    description TEXT,
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE seat_section (
    event_id VARCHAR(64)    NOT NULL REFERENCES event (id),
    sku      VARCHAR(64)    NOT NULL,
    name     VARCHAR(100)   NOT NULL,
    price    NUMERIC(12, 2) NOT NULL CHECK (price >= 0),
    capacity INTEGER        NOT NULL CHECK (capacity >= 0),
    PRIMARY KEY (event_id, sku)
);

CREATE TABLE product (
    sku      VARCHAR(64)    PRIMARY KEY,
    event_id VARCHAR(64)    REFERENCES event (id),
    name     VARCHAR(200)   NOT NULL,
    price    NUMERIC(12, 2) NOT NULL CHECK (price >= 0)
);

CREATE INDEX idx_event_starts_at ON event (starts_at);
CREATE INDEX idx_product_event ON product (event_id);
