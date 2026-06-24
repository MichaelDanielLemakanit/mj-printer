-- PrintShop schema
DROP TABLE IF EXISTS password_resets CASCADE;
DROP TABLE IF EXISTS order_status_history CASCADE;
DROP TABLE IF EXISTS orders CASCADE;
DROP TABLE IF EXISTS services CASCADE;
DROP TABLE IF EXISTS business_profiles CASCADE;
DROP TABLE IF EXISTS users CASCADE;

CREATE TABLE users (
    id              SERIAL PRIMARY KEY,
    role            TEXT NOT NULL CHECK (role IN ('owner','worker','customer')),
    full_name       TEXT NOT NULL,
    email           TEXT UNIQUE NOT NULL,
    phone           TEXT UNIQUE NOT NULL,
    mpesa_number    TEXT,                 -- customers only
    password_hash   TEXT NOT NULL,
    session_token   TEXT,                 -- enforces single concurrent session
    created_by      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE business_profiles (
    user_id          INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    business_name    TEXT NOT NULL,
    business_location TEXT NOT NULL,
    kra_pin          TEXT NOT NULL,
    owner_id_number  TEXT NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE services (
    id                      SERIAL PRIMARY KEY,
    name                    TEXT NOT NULL,                 -- e.g. "Screen-print Cotton T-shirt"
    category                TEXT NOT NULL,                 -- tshirt, hoodie, cap, trophy, screen, other
    print_method            TEXT NOT NULL,                 -- screen, dtg, dtf, PVC, sublimation, engraving
    price_full_service      NUMERIC(10,2) NOT NULL,        -- material + printing
    price_printing_only     NUMERIC(10,2) NOT NULL,        -- customer brings material
    base_minutes_per_item   INTEGER NOT NULL DEFAULT 15,   -- drives ETA
    is_active               BOOLEAN NOT NULL DEFAULT TRUE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE orders (
    id                  SERIAL PRIMARY KEY,
    customer_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    service_id          INTEGER NOT NULL REFERENCES services(id) ON DELETE RESTRICT,
    pricing_type        TEXT NOT NULL CHECK (pricing_type IN ('full_service','printing_only')),
    quantity            INTEGER NOT NULL CHECK (quantity > 0),
    notes               TEXT,
    design_file         TEXT,                              -- stored filename in static/uploads
    unit_price          NUMERIC(10,2) NOT NULL,            -- snapshot at order time
    total_price         NUMERIC(10,2) NOT NULL,
    estimated_minutes   INTEGER NOT NULL,                  -- snapshot at order time
    status              TEXT NOT NULL DEFAULT 'awaiting_payment'
                        CHECK (status IN ('awaiting_payment','payment_submitted','in_queue','in_progress','completed','rejected','cancelled')),
    mpesa_number        TEXT,
    mpesa_code          TEXT,
    mpesa_submitted_at  TIMESTAMPTZ,
    approved_at         TIMESTAMPTZ,                       -- FIFO ordering key
    approved_by         INTEGER REFERENCES users(id),
    assigned_worker_id  INTEGER REFERENCES users(id),
    completed_at        TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_orders_queue ON orders(status, approved_at);
CREATE INDEX idx_orders_customer ON orders(customer_id, created_at DESC);
CREATE INDEX idx_orders_created ON orders(created_at DESC);

CREATE TABLE order_status_history (
    id          SERIAL PRIMARY KEY,
    order_id    INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    from_status TEXT,
    to_status   TEXT NOT NULL,
    changed_by  INTEGER REFERENCES users(id),
    note        TEXT,
    changed_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE password_resets (
    id          SERIAL PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    code        TEXT NOT NULL,
    expires_at  TIMESTAMPTZ NOT NULL,
    used        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Seed a few services so the app is usable out of the box
INSERT INTO services (name, category, print_method, price_full_service, price_printing_only, base_minutes_per_item) VALUES
 ('Cotton T-Shirt — Screen Print',  'tshirt', 'screen',      900,  400, 25),
 ('Synthetic T-Shirt — Sublimation','tshirt', 'sublimation', 1100, 500, 20),
 ('Hoodie — DTF Print',             'hoodie', 'dtf',         2200, 900, 30),
 ('Cap — PVC',                    'cap',    'PVC',       700,  300, 15),
 ('Trophy — Engraving',             'trophy', 'engraving',   1500, 800, 40);
