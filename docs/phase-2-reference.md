# Phase 2 Reference — Databases, SQL, ETL, and Python Engineering

A study guide for everything covered in Phase 2. Skim it for review, or scroll to a specific topic when you need a refresher.

---

## Table of Contents

1. [Databases & SQL](#1-databases--sql)
2. [ETL Patterns](#2-etl-patterns)
3. [SQLAlchemy & pandas ↔ SQL](#3-sqlalchemy--pandas--sql)
4. [Python Engineering](#4-python-engineering)

---

# 1. Databases & SQL

## 1.1 Why databases exist (vs Excel/CSVs)

Excel and CSVs are fine for small, one-off datasets. But at any real scale, they break down. Four categories of pain that databases solve:

### Speed

Excel/CSV: loads the entire file into RAM. Filtering "customers who spent > £100" scans every row every time.

Database: uses **indexes** — lookup structures that let it jump straight to matching rows.

```
100M rows filter with:
  - Full CSV scan:  ~30 seconds
  - Indexed DB:     ~0.01 seconds
```

### Integrity

Excel: someone types "N/A" into a numeric column, Excel shrugs. Later your `SUM()` errors mysteriously.

Database: the **schema** declares each column's type. Bad data is rejected at write time.

```sql
-- The DB enforces this — you cannot INSERT a string here.
quantity INTEGER NOT NULL
```

### Concurrency

Excel: two people editing at once → one silently overwrites the other (or file lock error).

Database: many users can read simultaneously. Writes are serialized safely via **transactions**.

### Schema

Excel: columns are whatever the last person made them. No documentation, no validation.

Database: schema is *declared* in code, version-controlled, reviewed.

```sql
CREATE TABLE transactions (
    transaction_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice         TEXT    NOT NULL,
    quantity        INTEGER NOT NULL,
    price           REAL    NOT NULL
);
```

**Rule of thumb:** if your data will be queried more than once, put it in a database.

---

## 1.2 Client-server vs embedded databases

There are two architectural families of relational databases.

### Client-server databases

The DB is a **separate server process** running 24/7. Your application connects over a network (or Unix socket).

**Examples:** PostgreSQL, MySQL, SQL Server, Oracle

**Strengths:**
- Handle many concurrent users
- Massive scale (terabytes+)
- Full user permissions, roles, audit logging

**Weaknesses:**
- Requires installation, configuration, running as a service
- Network config, port setup, user management
- Overkill for prototypes and solo projects

### Embedded databases

The DB lives **inside your application** as a library. No server, no daemon. The database is a **single file on disk**.

**Examples:** SQLite, DuckDB

**Strengths:**
- Zero setup — comes built into Python via the `sqlite3` module
- The DB is just a file — copy it, back it up, ship it in your repo
- Runs anywhere your app runs

**Weaknesses:**
- Only one writer at a time (readers are unlimited)
- Single-machine only (can't shard across servers)

### Decision matrix

| Scenario | Pick |
|---|---|
| Learning, prototype, portfolio project | **SQLite** |
| Data fits on one machine, few writers | **SQLite** |
| Mobile app local storage | **SQLite** |
| Analytics on data lakes/parquet | **DuckDB** |
| Web app with many concurrent users | **PostgreSQL** |
| Enterprise, need paid support | **PostgreSQL / SQL Server / Oracle** |

**For our project: SQLite is genuinely the right choice.** A million rows on one machine, no other users, and it's already in Python.

---

## 1.3 Schema design

Schema = the structure of a database: which tables, which columns, which types, which relationships.

### Primary keys (PK)

Every table should have a column (or combination) that **uniquely identifies each row**. This is the primary key.

```sql
CREATE TABLE transactions (
    transaction_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    ...
);
```

- `PRIMARY KEY` — this column identifies rows uniquely; must be unique and never null
- `AUTOINCREMENT` — the DB assigns 1, 2, 3, ... automatically when you insert

**Why manufacture an ID?** Our raw data has `Invoice` and `StockCode`, but the pair can repeat (same product on same invoice, split into two line items). No natural unique key existed, so we created one.

### NOT NULL constraints

Say a column *must* have a value. The DB rejects inserts that leave it empty.

```sql
customer_id INTEGER NOT NULL   -- can't insert without a customer_id
description TEXT               -- description is optional
```

**This is a data quality gate at the schema level.** Even if your Python has bugs, garbage rows can't get in.

### Indexes

An index is a separate lookup structure the DB maintains for a column. Without one, every query scans the whole table.

```sql
CREATE INDEX idx_txn_customer ON transactions(customer_id);
```

**Example impact:**
```sql
SELECT * FROM transactions WHERE customer_id = 12345;
-- Without index: scan all 780,000 rows
-- With index:    look up directly, ~microseconds
```

**Trade-off:** indexes speed up reads but slow down writes (the DB has to update the index too) and use disk space. Rule: index columns you frequently filter, join, or group by.

### Denormalized wide tables

**"Normalized"** = each fact lives in exactly one place. To reassemble a full picture, you JOIN tables.

**"Denormalized" / wide** = one big flat table with everything, even if some values repeat.

```
Normalized:                          Denormalized:
  customers (id, country)              transactions
  orders    (id, customer_id, date)      (invoice, date, customer_id, country, ...)
  items     (order_id, product, qty)

Requires JOINs                       No JOINs needed
Storage-efficient                    Redundant (country repeats on every row)
```

**When to pick which?**

| Situation | Style |
|---|---|
| High-write OLTP system (bank, e-commerce checkout) | Normalized |
| Analytical / reporting workload | Denormalized (wide) |
| Small dataset, learning project | Wide (simpler) |
| Modern warehouses (Snowflake, BigQuery, DuckDB) | Wide (industry direction) |

We picked wide for our project. Simpler queries, no JOINs, small enough that redundancy costs nothing.

---

## 1.4 Basic SQL

### `SELECT` — get columns

```sql
SELECT customer_id, country FROM transactions;
```

- `SELECT *` = all columns (fine in the terminal, avoid in production code — column changes silently break stuff)

### `WHERE` — filter rows

```sql
SELECT * FROM transactions
WHERE country = 'United Kingdom';
```

Comparison operators: `=`, `!=` or `<>`, `<`, `<=`, `>`, `>=`
Combine with: `AND`, `OR`, `NOT`

```sql
WHERE country = 'United Kingdom'
  AND quantity > 10
  AND invoice_date >= '2011-01-01';
```

Special operators:
- `IN (list)` — `WHERE country IN ('UK', 'France', 'Germany')`
- `BETWEEN a AND b` — `WHERE price BETWEEN 5 AND 10`
- `LIKE 'pattern'` — `WHERE invoice LIKE 'C%'` (starts with C)
- `IS NULL` / `IS NOT NULL` — don't use `= NULL`, it always returns null

### `GROUP BY` — bucket rows for aggregation

`GROUP BY` collapses rows that share a value in a column, so aggregates (`COUNT`, `SUM`, etc.) apply per bucket.

```sql
SELECT
    country,
    COUNT(*) AS num_rows,
    SUM(line_total) AS total_revenue
FROM transactions
GROUP BY country;
```

**Rule:** every non-aggregated column in `SELECT` must appear in `GROUP BY`.

### `ORDER BY` — sort results

```sql
SELECT * FROM transactions
ORDER BY invoice_date DESC;   -- descending
```

Sort by multiple columns (primary, then tiebreaker):

```sql
ORDER BY country ASC, invoice_date DESC;
```

### `LIMIT` — cap rows returned

```sql
SELECT * FROM transactions
ORDER BY line_total DESC
LIMIT 10;    -- top 10 by revenue
```

### Aggregates

| Function | What it does |
|---|---|
| `COUNT(*)` | Count all rows |
| `COUNT(col)` | Count non-null values in `col` |
| `COUNT(DISTINCT col)` | Count unique values |
| `SUM(col)` | Add up values |
| `AVG(col)` | Average |
| `MIN(col)` / `MAX(col)` | Smallest / largest |

```sql
SELECT
    COUNT(*)                    AS total_rows,
    COUNT(DISTINCT customer_id) AS unique_customers,
    SUM(line_total)             AS total_revenue,
    AVG(line_total)             AS avg_line_value,
    MIN(invoice_date)           AS first_transaction,
    MAX(invoice_date)           AS last_transaction
FROM transactions;
```

### Combining it all — the standard query shape

```sql
SELECT   <columns and aggregates>
FROM     <table>
WHERE    <row-level filter>
GROUP BY <bucket columns>
HAVING   <bucket-level filter>       -- like WHERE but for aggregates
ORDER BY <sort columns>
LIMIT    <n>;
```

**The execution order is different from the written order:** SQL runs `FROM → WHERE → GROUP BY → HAVING → SELECT → ORDER BY → LIMIT`. That's why you can't use a `SELECT` alias in `WHERE` (WHERE runs first) but you can in `ORDER BY` (ORDER BY runs last).

---

## 1.5 Advanced SQL

### CTEs (Common Table Expressions) — `WITH`

A CTE is a named sub-query that you can reference below. It makes complex queries readable.

**Without a CTE (nested, hard to read):**

```sql
SELECT customer_id, total
FROM (
    SELECT customer_id, SUM(line_total) AS total
    FROM transactions
    GROUP BY customer_id
) AS totals
WHERE total > 1000;
```

**With a CTE (linear, English-order):**

```sql
WITH customer_totals AS (
    SELECT customer_id, SUM(line_total) AS total
    FROM transactions
    GROUP BY customer_id
)
SELECT customer_id, total
FROM customer_totals
WHERE total > 1000;
```

You can chain multiple CTEs:

```sql
WITH
uk_only AS (
    SELECT * FROM transactions WHERE country = 'United Kingdom'
),
customer_totals AS (
    SELECT customer_id, SUM(line_total) AS total
    FROM uk_only
    GROUP BY customer_id
)
SELECT * FROM customer_totals
WHERE total > 1000;
```

### `julianday()` — date arithmetic in SQLite

SQLite stores dates as strings, but has functions to treat them as numbers. `julianday()` converts a date to a **floating-point day count** (days since Nov 24, 4714 BC — for astronomy nerds).

**Days between two dates:**

```sql
SELECT
    julianday('2011-12-09') - julianday('2011-01-01') AS days_diff;
-- Result: 342.0
```

**Days since last purchase per customer (real churn use):**

```sql
SELECT
    customer_id,
    CAST(julianday('2011-12-09') - julianday(MAX(invoice_date)) AS INTEGER) AS days_since_last_order
FROM transactions
GROUP BY customer_id;
```

### `CAST(x AS type)` — type conversion

```sql
CAST(3.7 AS INTEGER)         -- → 3 (truncates)
CAST('42' AS INTEGER)        -- → 42
CAST(price AS TEXT)          -- → "1.99"
```

Use it when SQLite's implicit type juggling isn't quite right, or to strip decimals from `julianday()` differences.

### `substr(text, start, length)` — extract substring

```sql
substr('2011-12-09 12:50:00', 1, 7)   -- → '2011-12'
substr('2011-12-09', 6, 2)            -- → '12'
```

**The date-bucket-by-month trick:** since our dates are ISO 8601 strings, chopping the first 7 chars gives us `'YYYY-MM'` — instant month grouping.

```sql
SELECT
    substr(invoice_date, 1, 7) AS month,
    SUM(line_total) AS revenue
FROM transactions
GROUP BY month
ORDER BY month;
```

**Common substr patterns:**

| Slice | Result | Meaning |
|---|---|---|
| `substr(d, 1, 4)` | `'2011'` | Year |
| `substr(d, 1, 7)` | `'2011-12'` | Year-month |
| `substr(d, 1, 10)` | `'2011-12-09'` | Date only |
| `substr(d, 12, 2)` | `'12'` | Hour |

---

# 2. ETL Patterns

## 2.1 Extract / Transform / Load separation

ETL = the 50-year-old pattern for every data pipeline.

```
┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│   EXTRACT    │ →  │  TRANSFORM   │ →  │     LOAD     │
│              │    │              │    │              │
│ Read raw     │    │ Clean, shape │    │ Write to     │
│ from source  │    │ validate     │    │ target       │
└──────────────┘    └──────────────┘    └──────────────┘
```

### Why separate them?

- **Debuggability** — load fails? You don't have to re-download 45MB of Excel
- **Testability** — each function does one thing → each function can be unit-tested
- **Flexibility** — swap the source (CSV → API) without touching transform logic
- **Clarity** — anyone reading `transform.py` knows *exactly* what business rules apply

### What belongs in each

| Stage | Belongs here | Does NOT belong here |
|---|---|---|
| Extract | reading files, calling APIs, DB queries | any filtering, cleaning, joining |
| Transform | filtering, dropping, casting types, computing derived columns, joining datasets | fetching data, writing to storage |
| Load | schema creation, inserts, upserts | any business logic |

**Rule of thumb:** if you can't describe a function's stage in one word, it's doing too much.

### Our project's implementation

```python
# src/run_etl.py
raw   = load_raw_excel()   # Extract  → reads Excel
clean = transform(raw)     # Transform → applies 6 cleaning rules
load(clean)                # Load     → applies schema + bulk insert
```

Three lines, three files, three focused responsibilities.

---

## 2.2 Idempotency

**Definition:** running the pipeline twice produces the same result as running it once.

If your pipeline is *not* idempotent, running it after a failure/retry might:
- Duplicate rows
- Double-count metrics
- Corrupt the target

### The `DROP TABLE IF EXISTS` pattern

```sql
DROP TABLE IF EXISTS transactions;

CREATE TABLE transactions (
    ...
);
```

Every ETL run **destroys and recreates** the table. Guaranteed clean state.

- `DROP TABLE IF EXISTS` — the `IF EXISTS` prevents an error on the first run when the table doesn't exist yet
- Followed by `CREATE TABLE` — fresh schema

### Alternative: upserts

For huge datasets where full rebuilds are too expensive, use **upsert** (update-or-insert):

```sql
-- SQLite syntax
INSERT INTO transactions (transaction_id, ...)
VALUES (?, ...)
ON CONFLICT(transaction_id) DO UPDATE SET
    quantity = excluded.quantity,
    price = excluded.price;
```

For our project, full rebuild is fine — takes ~2 min, runs on demand.

---

## 2.3 Data quality gates via `assert`

**"Fail loudly if the data is wrong."** Never let a broken pipeline silently write garbage to production.

Python's `assert` statement raises `AssertionError` if the condition is False:

```python
def _assert_quality(df: pd.DataFrame) -> None:
    assert len(df) > 100_000, f"Suspiciously few clean rows: {len(df)}"
    assert df["customer_id"].isna().sum() == 0, "customer_id still has NaN"
    assert (df["quantity"] > 0).all(), "quantity has non-positive values"
    assert (df["price"] > 0).all(), "price has non-positive values"
    assert df["invoice_date"].notna().all(), "invoice_date has nulls"
```

**Where to put quality gates:**
- After transform, before load (catch dirty data before it hits the DB)
- After load, as a verification (catch bad inserts)

**Pattern:** state your invariants as executable code. If a rule changes, the assertion is the first thing to update.

### `assert` vs `raise`

- **`assert`** — for debugging invariants. Can be stripped in production with `python -O`. Fine for pipelines that always run in dev.
- **`raise ValueError("...")`** — for production code that *must* enforce the check regardless of optimization flags.

For an ETL: `assert` is fine. For a public library: prefer `raise`.

---

## 2.4 One cleaning rule per function

Instead of one giant `clean(df)` function with everything in it, split into small named functions:

```python
def _drop_missing_customer(df):
    before = df
    df = df.dropna(subset=["customer_id"])
    _log_drop(before, df, "missing customer_id")
    return df

def _drop_cancellations(df):
    before = df
    df = df[~df["invoice"].astype(str).str.startswith("C")]
    _log_drop(before, df, "cancellation invoices")
    return df

def transform(df):
    df = _rename_columns(df)
    df = _drop_missing_customer(df)
    df = _drop_cancellations(df)
    df = _drop_non_positive_quantities(df)
    df = _drop_non_positive_prices(df)
    df = _drop_duplicates(df)
    df = _cast_types(df)
    df = _add_line_total(df)
    _assert_quality(df)
    return df
```

**Benefits:**

- **Reviewability** — each function fits in your head
- **Testability** — write a unit test per rule
- **Composition** — `transform()` reads like a recipe
- **Observability** — one log line per step

### The leading underscore convention

```python
def _drop_missing_customer(df): ...   # internal helper
def transform(df): ...                # public API
```

`_` prefix means "internal, don't rely on this." It's a Python community convention, not enforced by the language, but respected everywhere.

---

## 2.5 Structured logging — the "data funnel"

Never use `print()` in real code. Use the `logging` module.

### Per-module logger

```python
# Top of every module
import logging
logger = logging.getLogger(__name__)
```

`__name__` evaluates to the module's dotted name (`"src.transform"`), so every log line self-labels its origin.

### The before/after diff pattern

```python
def _log_drop(df_before, df_after, reason):
    dropped = len(df_before) - len(df_after)
    pct = dropped / len(df_before) * 100 if len(df_before) else 0
    logger.info("  drop %-30s -> removed %7d rows (%.2f%%)",
                reason, dropped, pct)

def _drop_cancellations(df):
    before = df
    df = df[~df["invoice"].astype(str).str.startswith("C")]
    _log_drop(before, df, "cancellation invoices")
    return df
```

**Output — the "data funnel":**

```
drop missing customer_id       -> removed  243007 rows (22.77%)
drop cancellation invoices     -> removed   18744 rows (2.27%)
drop quantity <= 0             -> removed       0 rows (0.00%)
drop price <= 0                -> removed      71 rows (0.01%)
drop exact duplicate rows      -> removed   26124 rows (3.24%)
```

You can literally see the data narrowing at each step. When one number is unexpectedly huge, you know exactly which rule to investigate.

### Log levels

| Level | When to use |
|---|---|
| `DEBUG` | Detailed diagnostic info (variable dumps, intermediate state) |
| `INFO` | Normal operational events ("Starting ETL", "Inserted 1000 rows") |
| `WARNING` | Something unexpected but not broken ("Retrying API call") |
| `ERROR` | Something broke but the app can continue |
| `CRITICAL` | The app is about to die |

Configure once at the entry point:

```python
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
```

Every module's logger inherits this config automatically.

---

# 3. SQLAlchemy & pandas ↔ SQL

## 3.1 Engines & connection strings

An **Engine** is SQLAlchemy's abstraction for "the database" — a factory that creates connections, plus a connection pool.

```python
from sqlalchemy import create_engine

engine = create_engine("sqlite:///data/processed/retail.db")
```

You create it once, hand it to anything that needs the database.

### Connection string format

Universal shape: `dialect+driver://user:password@host:port/database`

| DB | Example URL |
|---|---|
| SQLite (file) | `sqlite:///data/retail.db` |
| SQLite (in-memory) | `sqlite:///:memory:` |
| PostgreSQL | `postgresql+psycopg://user:pass@localhost:5432/mydb` |
| MySQL | `mysql+pymysql://user:pass@localhost/mydb` |

**Why the same Python code works across all of them:** SQLAlchemy translates your calls to each dialect's specific SQL. Change one string → app now runs on Postgres.

### The `sqlite:///` triple slash

- `sqlite://` — the scheme
- `/` — the host (empty for SQLite, since there's no server)
- `data/processed/retail.db` — path to the file

Absolute path on Unix: `sqlite:////absolute/path/to/db.db` (four slashes — the extra `/` is the leading slash of the absolute path).

---

## 3.2 Transactions — `engine.begin()`

A **transaction** is an atomic group of DB operations. Either they all commit, or they all roll back.

```python
with engine.begin() as conn:
    conn.execute(text("DELETE FROM transactions WHERE customer_id = 12345"))
    conn.execute(text("INSERT INTO audit_log (...) VALUES (...)"))
    # If either fails, BOTH are rolled back.
    # If both succeed, they're committed together when the block exits.
```

### `engine.connect()` vs `engine.begin()`

| Method | Behavior | Use when |
|---|---|---|
| `engine.connect()` | Opens a connection, no auto-transaction | Read-only queries |
| `engine.begin()` | Opens a connection *in a transaction* | Any writes |

**Rule of thumb:** if you're changing data, use `.begin()`.

### Reading data (no transaction needed)

```python
with engine.connect() as conn:
    result = conn.execute(text("SELECT COUNT(*) FROM transactions"))
    count = result.scalar_one()
```

- `.execute(text(...))` — run the SQL
- `.scalar_one()` — expect exactly one row, one column; return the value

Other result-fetching methods:
- `.fetchone()` → single row (tuple)
- `.fetchall()` → list of rows
- `.mappings().all()` → list of dicts (column names as keys)

---

## 3.3 `pd.read_sql()` and `df.to_sql()`

The two pandas methods that bridge the pandas ↔ SQL world.

### Reading — `pd.read_sql(query, engine)`

```python
import pandas as pd
from sqlalchemy import create_engine

engine = create_engine("sqlite:///data/processed/retail.db")

df = pd.read_sql(
    "SELECT country, SUM(line_total) AS revenue FROM transactions GROUP BY country",
    engine
)
print(df.head())
```

Returns a DataFrame. Now you have SQL's speed *and* pandas' analytical power. Best of both worlds.

### Writing — `df.to_sql(name, engine, ...)`

```python
df.to_sql(
    name="transactions",       # target table
    con=engine,                # the engine
    if_exists="append",        # what to do if table exists
    index=False,               # don't write pandas' row index as a column
    chunksize=1_000,           # rows per INSERT batch
    method="multi",            # one INSERT with many VALUES tuples
)
```

**`if_exists` options:**

| Value | Behavior |
|---|---|
| `"fail"` | Raise error if table exists |
| `"replace"` | **Drop the table** and let pandas recreate it (loses your schema!) |
| `"append"` | Insert into existing table |

**Warning about `"replace"`:** it wipes your carefully-designed schema and lets pandas invent one. Use `"append"` after you've applied your own `CREATE TABLE`.

---

## 3.4 The SQLite parameter-limit debugging lesson

### The error we hit

```
sqlite3.OperationalError: too many SQL variables
```

### What caused it

With `method="multi"`, pandas builds ONE big INSERT per chunk:

```sql
INSERT INTO transactions (col1, col2, ..., col9)
VALUES
    (?, ?, ?, ?, ?, ?, ?, ?, ?),   -- row 1: 9 placeholders
    (?, ?, ?, ?, ?, ?, ?, ?, ?),   -- row 2: 9 placeholders
    ...
    (?, ?, ?, ?, ?, ?, ?, ?, ?);   -- row 10000
```

**Total placeholders:** `chunksize × num_columns` = `10,000 × 9` = **90,000 `?` placeholders**.

**SQLite's hard limit:** 32,766 placeholders per statement (used to be 999 in older versions).

### The fix

**Formula:** `chunksize × num_columns ≤ 32_766`

For 9 columns → chunk size ≤ ~3,600 → we picked 1,000 for headroom.

```python
df.to_sql(
    name="transactions",
    con=engine,
    if_exists="append",
    index=False,
    chunksize=1_000,       # 1000 * 9 = 9000 placeholders, safely under cap
    method="multi",
)
```

### The general lesson

**Every database has quirky limits.** When you hit one:
1. Read the stack trace — the error message often names the limit
2. Search "sqlite too many SQL variables" or your DB + the exact error
3. Find the numeric limit
4. Adjust config so you stay under it

You can't memorize every DB's quirks. You *can* learn to hit them fast and google efficiently.

---

## 3.5 `chunksize` and `method="multi"`

Two `to_sql` arguments that dictate insert performance.

### `chunksize` — batch size

Without `chunksize`, pandas tries to send *all* rows in a single INSERT. Two problems:
- Memory usage spikes (all row values loaded at once)
- If one row is bad, the whole batch fails (all-or-nothing)

With `chunksize=1000`, pandas sends 1000 rows at a time. Progress is incremental, memory bounded.

### `method="multi"` — one INSERT per batch

Two modes for how pandas executes each chunk:

**Default (no method):** one INSERT per row.
```sql
INSERT INTO t (a, b) VALUES (?, ?);   -- row 1
INSERT INTO t (a, b) VALUES (?, ?);   -- row 2
INSERT INTO t (a, b) VALUES (?, ?);   -- row 3
...  (thousands of separate statements)
```

**`method="multi"`:** one INSERT with many tuples.
```sql
INSERT INTO t (a, b) VALUES (?, ?), (?, ?), (?, ?), ...;
```

**Speedup:** 10–100x faster because there's one round-trip per chunk instead of one per row.

### Combined trade-off

```python
# Bad: massive INSERT, hits parameter limit
chunksize=100_000, method="multi"

# Bad: chunksize too small, per-row overhead dominates
chunksize=10, method="multi"

# Good: fast and safe
chunksize=1_000, method="multi"
```

Rule: pick the largest chunksize that stays under `param_limit / num_columns`. For SQLite that's roughly `chunksize ≤ 3000 / num_columns`.

---

# 4. Python Engineering

## 4.1 Packages and `__init__.py`

A **module** = a single `.py` file.
A **package** = a folder of related modules, marked by an `__init__.py`.

### The magic file

```
src/
├── __init__.py     ← makes src/ a package (can be empty)
├── extract.py
├── transform.py
└── load.py
```

`__init__.py` runs when the package is first imported. Usually empty or a short docstring:

```python
# src/__init__.py
"""Customer churn ETL and modeling package."""
```

### Importing across modules

Once `src/` is a package, you can do:

```python
from src.extract import load_raw_excel
from src.transform import transform
from src.load import load
```

This works from **anywhere in the project** (assuming Python is run from the project root).

### Namespace packages (modern Python)

Since Python 3.3, `__init__.py` is technically optional — folders without one still work as "namespace packages." But:
- Behavior is subtly different (harder to debug)
- Tooling (linters, IDEs) sometimes assumes it's there
- **Best practice: always include it**, even if empty

---

## 4.2 `python -m package.module` vs `python path/to/file.py`

Two ways to run Python code. They look similar but behave very differently.

### `python src/run_etl.py`

- Runs the file as a **script**
- `src/` is NOT recognized as a package
- Imports like `from src.extract import ...` **fail** with `ModuleNotFoundError`

### `python -m src.run_etl`

- Runs the module **inside its package context**
- `src/` IS recognized as a package
- All internal imports work

**Rule of thumb:** if your file has any `from src.X import Y` or `from .X import Y`, run it with `-m`.

### Why?

`python file.py` puts `file.py`'s folder on `sys.path`. So `src/run_etl.py` gets `src/` on the path — meaning `from extract import ...` would work, but `from src.extract import ...` won't (`src` isn't on the path).

`python -m src.run_etl` puts the current directory (the project root) on `sys.path`. So `src` IS visible, and `from src.extract import ...` works.

---

## 4.3 Per-module logging

Configure once at the entry point; use everywhere.

### Entry point (only once per app)

```python
# src/run_etl.py
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
```

Format placeholders:
- `%(asctime)s` — timestamp
- `%(levelname)s` — INFO / WARNING / etc.
- `%(name)s` — the logger's name (auto-set to module's dotted name)
- `%(message)s` — the actual message

### In every other module

```python
# src/extract.py
import logging
logger = logging.getLogger(__name__)

def load_raw_excel(path):
    logger.info("Reading Excel workbook: %s", path)
    ...
```

`__name__` is `"src.extract"` → every log line auto-labels itself with the module.

### Why not `print()`?

| `print()` | `logger.info()` |
|---|---|
| Anonymous | Self-labeled with module + level |
| Always fires | Filterable by level |
| Goes only to stdout | Can route to files, syslog, cloud services |
| No timestamp | Timestamped automatically |

`print()` is fine for one-off scripts. `logging` is the professional standard.

### Lazy string formatting

```python
# GOOD — args formatted only if the log level is enabled
logger.info("Loaded %d rows from %s", n, path)

# BAD — string built even if log is filtered out (wasted work)
logger.info(f"Loaded {n} rows from {path}")
```

Small optimization, universal habit.

---

## 4.4 Type hints, docstrings, PEP 8, `sys.exit()` in main()

### Type hints

Annotate arguments and return types. Not enforced at runtime, but:
- IDE autocomplete becomes accurate
- Static checkers (mypy) catch bugs
- Documents intent

```python
def transform(df: pd.DataFrame) -> pd.DataFrame:
    ...

def load(df: pd.DataFrame, db_path: Path = DB_PATH) -> None:
    ...

def total_rows(engine: Engine) -> int:
    ...
```

Common types you'll write:

```python
from typing import Optional, Union
from pathlib import Path

def f(name: str,                        # a string
      count: int,                        # an integer
      price: float,                      # a float
      is_active: bool,                   # a boolean
      tags: list[str],                   # a list of strings
      config: dict[str, int],            # dict from string keys to int values
      maybe_name: Optional[str],         # str or None
      path: Path = Path("./default")     # default argument
      ) -> None:                         # no return value
    ...
```

### Docstrings

Every module, class, and function gets a docstring. Format:

```python
def transform(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply all cleaning rules and return a schema-ready DataFrame.

    Rules are run in order; each drops rows and logs a diff.
    Raises AssertionError if quality gates fail.
    """
    ...
```

Docstrings become:
- IDE hover-tooltips
- `help(function_name)` output
- Auto-generated documentation

### PEP 8 — Python's style guide

Highlights of what real codebases enforce:

| Rule | Example |
|---|---|
| 4 spaces per indent (never tabs) | `    if x:` |
| Lines ≤ 79 chars (or 100 in modern codebases) | (wrap long lines) |
| `snake_case` for functions & variables | `def load_data():` |
| `UPPER_CASE` for constants | `DEFAULT_PORT = 5432` |
| `CamelCase` for classes | `class TransactionLoader:` |
| Two blank lines between top-level defs | (breathing room) |
| One blank line between methods inside a class | |
| Imports at top, grouped: stdlib / 3rd-party / local | (see below) |

**Import grouping:**

```python
# 1. Standard library
import logging
from pathlib import Path

# 2. Third-party
import pandas as pd
from sqlalchemy import create_engine

# 3. Local (your project)
from src.extract import load_raw_excel
```

Blank line between each group. `black` and `ruff` auto-format most of this — install one and forget about style.

### `sys.exit()` in main()

Command-line programs return an **exit code**: 0 for success, non-zero for failure. Shells and CI systems use this to know if the command worked.

```python
import sys

def main() -> int:
    try:
        run_pipeline()
    except Exception:
        logger.exception("Pipeline failed")
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

- `main()` returns an int
- `sys.exit(main())` uses that int as the process's exit code
- CI system sees non-zero → knows the build failed

Without this, a crashing pipeline might return 0 and CI would think it succeeded silently.

---

## 4.5 Reading stack traces

The single most valuable Python skill after "write code that runs." Every professional Python engineer reads tracebacks fluently. Practice pays off forever.

### Anatomy of a stack trace

```
Traceback (most recent call last):
  File "src/run_etl.py", line 28, in main
    load(clean)
  File "src/load.py", line 62, in load
    insert_dataframe(df, engine)
  File "src/load.py", line 50, in insert_dataframe
    df.to_sql(...)
  File ".../pandas/io/sql.py", line 1679, in execute
    return execute_function(sql, *args)
sqlalchemy.exc.OperationalError: (sqlite3.OperationalError) too many SQL variables
[SQL: INSERT INTO transactions ...]
```

**Read it bottom-up:**

1. **Last line = error type + message.** Start here. That's what actually went wrong.
2. **`[SQL: ...]` or additional context.** SQLAlchemy prints the failed query — invaluable.
3. **Frames from bottom to top = call chain.** Bottom frame is where the error was raised. Going up, you see who called it, who called that caller, etc.
4. **First "your code" frame is your best clue.** Ignore internal library frames (pandas, sqlalchemy, etc.). Find the topmost frame in your own files — that's the line to fix.

### The specific error above

- **Error type:** `OperationalError`
- **Message:** "too many SQL variables"
- **Google this exact phrase.** First hit tells you SQLite's parameter limit.
- **Your code path:** `run_etl.py:28 → load.py:62 → load.py:50` → the failing call is `df.to_sql(...)` inside `insert_dataframe`
- **Fix location:** `load.py:50` — reduce `chunksize`

### Environment mismatch traces

Look at the paths in stack frames — they reveal which Python is running:

```
File c:\Users\eveli\AppData\Local\Programs\Python\Python313\Lib\site-packages\pandas\...
```

That path tells us the code was executed by the **global Python 3.13**, not our project's `.venv`. If pandas is missing or the wrong version, this path is your clue.

### The reflex to build

When you see a traceback:
1. **Don't panic**, don't scroll away
2. Read the bottom line first
3. Find your topmost frame
4. Read that line of your code
5. Ask: "what does the error message say is wrong with this line?"

Nine times out of ten, that's enough to solve it.

---

# Quick Reference — SQL Cheat Sheet

```sql
-- Basic query shape
SELECT   col1, col2, AGG(col3) AS name
FROM     table
WHERE    row_condition
GROUP BY col1, col2
HAVING   aggregate_condition
ORDER BY col1 DESC
LIMIT    n;

-- Common aggregates
COUNT(*), COUNT(DISTINCT col), SUM(col), AVG(col), MIN(col), MAX(col)

-- CTE for readability
WITH tmp AS (SELECT ...) SELECT ... FROM tmp;

-- Date bucketing (SQLite ISO 8601 dates)
substr(date_col, 1, 7)                        -- year-month
julianday(date_a) - julianday(date_b)         -- days between
CAST(x AS INTEGER)                            -- drop decimals

-- Filtering
WHERE col IN ('a', 'b')
WHERE col BETWEEN 1 AND 10
WHERE col LIKE 'C%'
WHERE col IS NULL
```

# Quick Reference — pandas ↔ SQL

```python
# Setup once
from sqlalchemy import create_engine, text
engine = create_engine("sqlite:///data/processed/retail.db")

# Read
df = pd.read_sql("SELECT * FROM transactions LIMIT 10", engine)

# Write
df.to_sql("transactions", engine,
          if_exists="append", index=False,
          chunksize=1_000, method="multi")

# Raw query (writes)
with engine.begin() as conn:
    conn.execute(text("DELETE FROM t WHERE id = :id"), {"id": 42})

# Raw query (single value)
with engine.connect() as conn:
    n = conn.execute(text("SELECT COUNT(*) FROM t")).scalar_one()
```
