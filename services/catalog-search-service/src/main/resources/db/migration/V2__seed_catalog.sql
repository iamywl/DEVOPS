-- Demo seed data (idempotent by construction: runs once under Flyway versioning)
INSERT INTO event (id, title, venue, starts_at, status, description) VALUES
 ('evt-1001', 'Aurora World Tour - Seoul', 'KSPO Dome',          TIMESTAMPTZ '2027-03-20 19:00:00+09', 'ON_SALE',  'Flagship concert, first-come first-served.'),
 ('evt-1002', 'Midnight Jazz Festival',    'Olympic Hall',       TIMESTAMPTZ '2027-04-11 18:00:00+09', 'ON_SALE',  'Two-day jazz festival.'),
 ('evt-1003', 'Kdrama OST Live',           'Jamsil Arena',       TIMESTAMPTZ '2027-05-02 17:00:00+09', 'UPCOMING', 'Sales open soon.');

INSERT INTO seat_section (event_id, sku, name, price, capacity) VALUES
 ('evt-1001', 'VIP', 'VIP Standing',  220000.00,  500),
 ('evt-1001', 'R',   'R Seat',        165000.00, 3000),
 ('evt-1001', 'S',   'S Seat',        121000.00, 6000),
 ('evt-1002', 'VIP', 'VIP Table',     180000.00,  200),
 ('evt-1002', 'GA',  'General Admission', 99000.00, 4000),
 ('evt-1003', 'R',   'R Seat',        143000.00, 2500),
 ('evt-1003', 'S',   'S Seat',         99000.00, 5000);

INSERT INTO product (sku, event_id, name, price) VALUES
 ('MD-TSHIRT-1001', 'evt-1001', 'Tour T-Shirt',        35000.00),
 ('MD-LIGHT-1001',  'evt-1001', 'Official Light Stick', 45000.00),
 ('MD-POSTER-1002', 'evt-1002', 'Festival Poster',      15000.00);
