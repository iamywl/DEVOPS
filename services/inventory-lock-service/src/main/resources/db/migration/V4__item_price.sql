-- known-limitations 12: the client must not decide what it pays. The unit price is loaded together with the stock and
-- the reserve step refuses an order whose amount is not unit_price * quantity. Prices are in KRW (the only currency sold).
CREATE TABLE item_price (
    event_id   VARCHAR(64)    NOT NULL,
    sku        VARCHAR(64)    NOT NULL,
    unit_price NUMERIC(12, 2) NOT NULL CHECK (unit_price > 0),
    updated_at TIMESTAMPTZ    NOT NULL DEFAULT now(),
    PRIMARY KEY (event_id, sku)
);
