-- Schema for the online retail transactions database.
-- Applied by src/load.py before loading data.
--
-- Design notes:
--   * Single wide "flat" fact table. Small dataset (~800k rows post-clean)
--     doesn't justify the JOIN cost of a normalized schema.
--   * All dates stored as ISO 8601 TEXT (SQLite has no native DATETIME type).
--   * line_total is precomputed for query ergonomics.
--   * Indexes cover the columns we'll filter/group by heavily.

DROP TABLE IF EXISTS transactions;

CREATE TABLE transactions (
    transaction_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice         TEXT    NOT NULL,
    stock_code      TEXT    NOT NULL,
    description     TEXT,
    quantity        INTEGER NOT NULL,
    price           REAL    NOT NULL,
    invoice_date    TEXT    NOT NULL,
    customer_id     INTEGER NOT NULL,
    country         TEXT    NOT NULL,
    line_total      REAL    NOT NULL
);

CREATE INDEX idx_txn_customer     ON transactions(customer_id);
CREATE INDEX idx_txn_invoice_date ON transactions(invoice_date);
CREATE INDEX idx_txn_country      ON transactions(country);
