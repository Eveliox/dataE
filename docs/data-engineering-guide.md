# Data Engineering Study Guide

Everything about the data-engineering half of this project — the plumbing that turned a 45 MB Excel file into a queryable database with a reproducible pipeline. Read straight through, or scroll to the section you need.

---

## Table of Contents

0. [The mindset](#0-the-data-engineering-mindset)
1. [Environment & reproducibility](#1-environment--reproducibility)
2. [Project structure](#2-project-structure)
3. [Data extraction (the "E" in ETL)](#3-data-extraction-the-e-in-etl)
4. [The ETL pattern](#4-the-etl-pattern)
5. [Databases: why, what, and SQLite](#5-databases-why-what-and-sqlite)
6. [SQL — from basic to intermediate](#6-sql--from-basic-to-intermediate)
7. [SQLAlchemy patterns](#7-sqlalchemy-patterns)
8. [pandas ↔ SQL bridge](#8-pandas--sql-bridge)
9. [Python engineering foundations](#9-python-engineering-foundations)
10. [Debugging methodology](#10-debugging-methodology)
11. [Data quality & defensive programming](#11-data-quality--defensive-programming)
12. [Real-world gotchas we hit](#12-real-world-gotchas-we-hit)
13. [Cheat sheets](#13-cheat-sheets)

---

# 0. The data engineering mindset

A data engineer's job is to make data **reliable, reproducible, and queryable**. Everything downstream (analysts, ML engineers, business dashboards) depends on the pipeline never lying, never silently breaking, and always being re-runnable.

Three principles run through everything in this guide:

### Principle 1 — Raw data is sacred

You *never* modify raw source data. If your cleaning script has a bug, you must be able to re-run it from the untouched original. This is why we separated `data/raw/` (never touched) from `data/processed/` (regenerated on demand).

### Principle 2 — The pipeline is the truth

Anyone (including future-you) should be able to `git clone` your repo and reproduce the exact same database with one command. Not "download the data manually, then run these three notebooks in this specific order, then don't forget to..." — one command.

### Principle 3 — Fail loudly, not silently

A pipeline that crashes with a clear error is *always* better than one that silently loads garbage. `assert` statements, quality gates, and NOT NULL constraints are your friends. Data disasters happen when broken pipelines quietly succeed for weeks before someone notices the dashboards are wrong.

---

# 1. Environment & reproducibility

## Virtual environments

**The problem:** Python has thousands of packages. Different projects need different versions. Project A might need pandas 1.5 while Project B needs pandas 2.1. If you install everything globally, projects break each other.

**The solution:** a **virtual environment** — a self-contained folder inside your project with its own Python interpreter and packages, isolated from your system.

```powershell
# Create the venv (one-time)
python -m venv .venv

# Activate it (each new terminal session)
.\.venv\Scripts\Activate.ps1     # Windows PowerShell
source .venv/bin/activate         # macOS/Linux

# Deactivate (when done)
deactivate
```

**Rule:** *Every* Python project gets its own venv. No exceptions. This is the #1 habit that separates "I can run scripts" from "I write professional Python."

The `.venv/` folder should be in `.gitignore` — anyone with your `requirements.txt` can recreate it in 30 seconds.

## `pip` and `requirements.txt`

`pip` is Python's package installer.

```powershell
pip install pandas sqlalchemy      # install packages
pip install -r requirements.txt    # install from a list
pip freeze > requirements.txt      # save current versions to a file
```

`pip freeze` outputs *every* installed package with its exact version:

```
pandas==3.0.5
sqlalchemy==2.0.51
numpy==2.5.1
...
```

This is the **reproducibility contract**. Anyone who clones your repo and runs `pip install -r requirements.txt` gets the *exact* same environment you had. No "works on my machine" mysteries.

**Habit:** update `requirements.txt` any time you `pip install` something new. The freeze command overwrites the whole file — do it after each dependency change.

## Why this matters

Reproducibility is *the* baseline for professional data work. A pipeline that only runs on your laptop, with the specific versions you happened to install last year, is worthless. A colleague, a reviewer, your future self on a new laptop — anyone should be able to reproduce your setup in minutes.

---

# 2. Project structure

The layout we used isn't arbitrary — every folder is a signal.

```
notsure/
├── .venv/                ← isolated Python environment (gitignored)
├── data/
│   ├── raw/              ← original untouched source files
│   └── processed/        ← cleaned outputs & the SQLite DB
├── docs/                 ← reference material, study guides
├── notebooks/            ← Jupyter for exploration
├── src/                  ← reusable Python modules
├── sql/                  ← standalone .sql files (schemas, queries)
├── .gitignore            ← what git should never track
├── requirements.txt      ← pinned dependencies
└── README.md             ← project front page
```

## Raw vs processed

**Raw data is sacred.** Never modify. If your ETL has a bug, you re-run it against the raw file. If you overwrote the raw file, you lost the ability to reproduce.

**Processed data is regenerable.** Delete the whole folder, run the pipeline, get it back.

## Notebooks vs src

| notebooks/ | src/ |
|---|---|
| Exploration, prototyping, "let me see what this looks like" | Reusable, tested, production-ready code |
| Cells run out of order | Modules run top-to-bottom |
| Fine to be messy | Should be clean |
| Not committed as final deliverable | The actual project deliverable |

**The workflow:** prototype in notebooks. Once you're happy with the logic, "graduate" it into `src/`. Now other notebooks and pipelines can `from src.transform import transform`.

## sql/

Real projects keep SQL in `.sql` files, separate from Python. Two reasons:
1. **Syntax highlighting** in your editor
2. **Any SQL client can run these files** (DB Browser for SQLite, DBeaver, VSCode extensions)

## `.gitignore`

Tells git which files to never track. Ours:

```
.venv/              # regenerable from requirements.txt
data/raw/*          # too big for git, often not redistributable
data/processed/*    # regenerable by running the pipeline
!data/raw/.gitkeep  # exception: keep the folder, ignore contents
*.db, *.sqlite      # databases
__pycache__/        # Python bytecode
.env                # secrets and API keys
```

**The `.gitkeep` trick:** git can't track empty folders. To keep a folder present but its contents ignored, put an empty `.gitkeep` file inside, then add `!path/.gitkeep` to your gitignore.

**Never commit:** secrets, huge binaries, virtual environments, generated artifacts. Set this up on day 1 — retroactively removing a leaked API key from git history is painful.

---

# 3. Data extraction (the "E" in ETL)

## Why automate downloads

You *could* click a link in your browser and save the file. Don't. Automating the download into a script gives you:

- **Reproducibility** — anyone can rebuild your data with one command
- **Documentation** — the code is a record of where data came from
- **Skill building** — real ETLs pull from URLs, APIs, or databases

## HTTP requests in Python

Python has multiple options. From simplest to most powerful:

- **`urllib.request`** — built into the standard library, no install needed. Good for simple downloads.
- **`requests`** — third-party but universally used. Nicer API, better for APIs.
- **`httpx`** — modern async/sync HTTP client. Overkill for basic downloads.

We used `urllib.request` because it comes free with Python and our need was minimal.

```python
from urllib.request import urlopen

with urlopen(url) as response:
    with open(dest, "wb") as f:
        while chunk := response.read(64 * 1024):
            f.write(chunk)
```

Two things worth noting:

**Streaming downloads.** We read in 64 KB chunks instead of loading the whole file into memory. For a 45 MB file it doesn't matter — but the habit scales to gigabyte-sized files without exhausting your RAM.

**The walrus operator `:=`** — assigns *and* returns a value. `while chunk := response.read(...)` reads a chunk, assigns it to `chunk`, and loops while the chunk is truthy (non-empty). Introduced in Python 3.8.

## `pathlib.Path` — the modern way to handle paths

Old-school Python used string concatenation and `os.path.join`. `pathlib` is far better.

```python
from pathlib import Path

# Build paths with the / operator (yes, really)
project_root = Path(__file__).resolve().parent.parent
raw_dir = project_root / "data" / "raw"
xlsx = raw_dir / "online_retail_II.xlsx"

# Useful methods
raw_dir.mkdir(parents=True, exist_ok=True)   # create folder + parents
xlsx.exists()                                # → True/False
xlsx.read_text()                             # read as text
xlsx.stat().st_size                          # file size in bytes
```

**Key trick — resolving relative to `__file__`:**

```python
PROJECT_ROOT = Path(__file__).resolve().parent.parent
```

- `__file__` — this script's path
- `.resolve()` — make absolute (turn any relative path into a full path)
- `.parent.parent` — walk up two folders (from `src/download_data.py` to project root)

This means your paths work no matter where the script is run from. Absolute + relative + robust.

## Reading Excel with pandas

```python
import pandas as pd

# Read a single sheet (default: first sheet)
df = pd.read_excel("file.xlsx", sheet_name="Year 2010-2011")

# Read all sheets as a dict of DataFrames
sheets = pd.read_excel("file.xlsx", sheet_name=None)
for name, df in sheets.items():
    print(name, df.shape)

# Combine multiple sheets vertically
combined = pd.concat(sheets.values(), ignore_index=True)
```

**Excel gotchas:**
- **Slow** — pandas' Excel reader is much slower than CSV. Loading our 45 MB file took ~40 seconds.
- **Type mangling** — Excel loves to convert things to floats, strings, or dates behind your back
- **Requires `openpyxl`** (`.xlsx`) or `xlrd` (`.xls`) as a dependency

**Rule:** if you have a choice, extract once from Excel and re-save as CSV, Parquet, or SQL. Never re-parse Excel in a loop.

---

# 4. The ETL pattern

**ETL = Extract, Transform, Load.** Fifty years old, still the fundamental data-pipeline pattern.

```
┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│   EXTRACT    │ →  │  TRANSFORM   │ →  │     LOAD     │
│              │    │              │    │              │
│ Read raw     │    │ Clean, shape,│    │ Write to     │
│ from source  │    │ validate     │    │ target       │
└──────────────┘    └──────────────┘    └──────────────┘
```

## The three stages

| Stage | Belongs here | Does NOT belong here |
|---|---|---|
| **Extract** | Reading files, calling APIs, DB queries | Filtering, cleaning, joining |
| **Transform** | Filtering, dropping, casting types, joining datasets, computing derived columns | Fetching data, writing to storage |
| **Load** | Schema creation, inserts, upserts | Any business logic |

**Rule of thumb:** if you can't describe a function's stage in one word, it's doing too much.

## Why separate them?

- **Debuggability** — if load fails, you don't have to re-download 45 MB of Excel
- **Testability** — each function does one thing → each function can be unit-tested
- **Flexibility** — swap the source (Excel → API) without touching transform logic
- **Clarity** — anyone reading `transform.py` knows exactly what business rules apply

## Idempotency

**Definition:** running the pipeline twice produces the same result as running it once.

If your pipeline is not idempotent, retries after failures might duplicate rows, double-count metrics, or corrupt the target.

**Our approach — the `DROP TABLE IF EXISTS` pattern:**

```sql
DROP TABLE IF EXISTS transactions;
CREATE TABLE transactions (...);
```

Every ETL run destroys and recreates. Guaranteed clean state.

**Alternatives for huge datasets** (where full rebuilds are too slow):
- **Upsert** — `INSERT ... ON CONFLICT DO UPDATE`. Adds new rows or updates existing.
- **Incremental** — only process rows added since the last run (tracked by timestamp or ID).

For our 780k-row learning project, full rebuild takes 2 minutes. Not worth the complexity of incremental logic.

## One cleaning rule per function

Bad code — one giant function:

```python
def clean(df):
    df = df.dropna(subset=['customer_id'])
    df = df[df['quantity'] > 0]
    df = df[df['price'] > 0]
    df = df[~df['invoice'].str.startswith('C')]
    df = df.drop_duplicates()
    # ... 50 more lines ...
    return df
```

Better code — one rule per function:

```python
def _drop_missing_customer(df):
    before = df
    df = df.dropna(subset=['customer_id'])
    _log_drop(before, df, "missing customer_id")
    return df

def _drop_cancellations(df):
    before = df
    df = df[~df['invoice'].astype(str).str.startswith('C')]
    _log_drop(before, df, "cancellation invoices")
    return df

def transform(df):
    df = _drop_missing_customer(df)
    df = _drop_cancellations(df)
    df = _drop_non_positive_quantities(df)
    # ... reads like a recipe ...
    return df
```

**Wins:**

- **Reviewability** — each function fits in your head
- **Testability** — write a unit test per rule
- **Composition** — `transform()` reads like a recipe
- **Observability** — one log line per step (the "data funnel")

The leading `_` prefix marks helpers as internal; only `transform()` is the public API.

## The "data funnel" logging pattern

```python
def _log_drop(before, after, reason):
    dropped = len(before) - len(after)
    pct = dropped / len(before) * 100
    logger.info("  drop %-30s -> removed %7d rows (%.2f%%)",
                reason, dropped, pct)
```

Output audit trail:

```
drop missing customer_id     -> removed  243007 rows (22.77%)
drop cancellation invoices   -> removed   18744 rows (2.27%)
drop quantity <= 0           -> removed       0 rows (0.00%)
drop price <= 0              -> removed      71 rows (0.01%)
drop exact duplicate rows    -> removed   26124 rows (3.24%)
```

You can *see* the data narrowing. When one number is unexpectedly huge, you know exactly which rule to investigate.

---

# 5. Databases: why, what, and SQLite

## Why databases beat Excel/CSV

Four categories of pain that databases solve:

| Excel/CSV | Database |
|---|---|
| Loads whole file into RAM | Queries only what's needed |
| Filter → full scan every time | Filter → indexed lookup |
| Silent type coercion | Schema-enforced types |
| One writer at a time (or corruption) | Concurrent access with transactions |

**Rule of thumb:** if your data will be queried more than once, put it in a database.

## Two families of databases

**Client-server** (PostgreSQL, MySQL, SQL Server): separate server process, handles many concurrent users, huge scale, but requires installation and configuration.

**Embedded** (SQLite, DuckDB): the DB is a library, the database is a single file on disk. Zero setup. Perfect for solo projects, prototypes, mobile apps.

## Why SQLite is the correct choice for our project

- No install — comes built into Python via `sqlite3`
- The DB is one file (`retail.db`) — copy, back up, ship with the repo
- Handles our 780k rows effortlessly
- Powers your phone, your browser, and many production systems

**When SQLite is not enough:** many concurrent writers, data too big for one machine, need distributed replication → graduate to PostgreSQL.

**The migration path:** if you used SQLAlchemy, moving from SQLite to Postgres is often a one-line URL change.

## Schema design

**Schema** = the structure: which tables, which columns, which types, which relationships.

### Primary keys (PK)

Every table needs a column (or combination) that uniquely identifies each row:

```sql
transaction_id INTEGER PRIMARY KEY AUTOINCREMENT
```

- `PRIMARY KEY` — this column identifies rows uniquely; must be unique and never null
- `AUTOINCREMENT` — the DB assigns 1, 2, 3, ... automatically

Our raw data had no natural unique key (invoice+stock_code can repeat), so we created one.

### NOT NULL constraints

```sql
customer_id INTEGER NOT NULL   -- required
description TEXT               -- optional
```

**Data quality gate at the schema level.** Even if your Python has bugs, garbage rows can't get in.

### Indexes

An index is a lookup structure the DB maintains for a column. Without one, every query scans the whole table.

```sql
CREATE INDEX idx_txn_customer ON transactions(customer_id);
```

**Speed impact:**
```
SELECT * FROM transactions WHERE customer_id = 12345;
  Without index: scan all 780,000 rows (~100ms)
  With index:    direct lookup       (~microseconds)
```

**Trade-off:** indexes speed up reads but slow down writes (the DB has to update the index too) and use disk space. Rule: index columns you frequently filter, join, or group by.

### Denormalized "wide" tables vs normalized

**Normalized:** each fact in one place; JOINs to reassemble.
```
customers, invoices, invoice_items — three tables, foreign keys
```

**Denormalized (wide):** everything in one table, some values repeat.
```
transactions — one big flat table
```

| Situation | Style |
|---|---|
| High-write OLTP (bank checkout) | Normalized |
| Analytical / reporting | Wide |
| Small dataset, learning project | Wide (simpler) |
| Modern warehouses (Snowflake, BigQuery, DuckDB) | Wide (industry direction) |

We chose wide. Simpler queries, no JOINs, redundancy costs nothing at our scale.

### SQLite's type system

SQLite has only 5 storage classes:

- `INTEGER` — whole numbers
- `REAL` — floating point
- `TEXT` — strings
- `BLOB` — binary
- `NULL` — absence of value

**No native date type.** We stored dates as ISO 8601 strings (`'2011-12-09 12:50:00'`). They sort correctly as text (lexicographic = chronological), round-trip cleanly to pandas, and any language can parse them.

---

# 6. SQL — from basic to intermediate

## The core query shape

```sql
SELECT   <columns and aggregates>
FROM     <table>
WHERE    <row-level filter>
GROUP BY <bucket columns>
HAVING   <bucket-level filter>       -- like WHERE but for aggregates
ORDER BY <sort columns>
LIMIT    <n>;
```

**The execution order is different from the written order:**

```
FROM → WHERE → GROUP BY → HAVING → SELECT → ORDER BY → LIMIT
```

That's why you can't use a `SELECT` alias in `WHERE` (WHERE runs first) but you *can* in `ORDER BY`.

## SELECT / WHERE / ORDER BY / LIMIT

```sql
SELECT customer_id, invoice_date, line_total
FROM transactions
WHERE country = 'United Kingdom'
  AND invoice_date >= '2011-01-01'
  AND quantity > 10
ORDER BY invoice_date DESC
LIMIT 100;
```

**Comparison operators:** `=`, `!=` or `<>`, `<`, `<=`, `>`, `>=`
**Logical:** `AND`, `OR`, `NOT`
**Special:**
- `IN (list)` — `WHERE country IN ('UK', 'France', 'Germany')`
- `BETWEEN a AND b` — `WHERE price BETWEEN 5 AND 10`
- `LIKE 'pattern'` — `WHERE invoice LIKE 'C%'` (starts with C). Also `_` = one char.
- `IS NULL` / `IS NOT NULL` — **don't use `= NULL`**, it always returns NULL

## GROUP BY and aggregates

`GROUP BY` collapses rows sharing a value, so aggregates apply per bucket.

```sql
SELECT
    country,
    COUNT(*)                       AS num_rows,
    COUNT(DISTINCT customer_id)    AS unique_customers,
    SUM(line_total)                AS total_revenue,
    AVG(line_total)                AS avg_line_value,
    MIN(invoice_date)              AS first_transaction,
    MAX(invoice_date)              AS last_transaction
FROM transactions
GROUP BY country;
```

**Rule:** every non-aggregated column in `SELECT` must appear in `GROUP BY`.

**Aggregates in SQL:**

| Function | Purpose |
|---|---|
| `COUNT(*)` | Count all rows |
| `COUNT(col)` | Count non-NULL values |
| `COUNT(DISTINCT col)` | Count unique values |
| `SUM(col)` | Add up |
| `AVG(col)` | Mean |
| `MIN(col)` / `MAX(col)` | Smallest / largest |

## CTEs — `WITH` clauses

Common Table Expressions are named sub-queries. They make complex queries readable.

Without a CTE — nested and hard to read:

```sql
SELECT customer_id, total FROM (
    SELECT customer_id, SUM(line_total) AS total
    FROM transactions GROUP BY customer_id
) AS totals
WHERE total > 1000;
```

With a CTE — linear:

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

Chain multiple CTEs by comma:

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
SELECT * FROM customer_totals WHERE total > 1000;
```

**The two-level aggregation pattern** — a specific CTE use case:

```sql
WITH per_invoice AS (
    -- First, roll up line-items into per-invoice totals
    SELECT customer_id, invoice, SUM(line_total) AS invoice_total
    FROM transactions
    GROUP BY customer_id, invoice
)
-- Then, average per-invoice totals per customer
SELECT customer_id, AVG(invoice_total) AS avg_basket_value
FROM per_invoice
GROUP BY customer_id;
```

Anytime you need "average of sums," "count of counts," etc., CTEs are the answer.

## Date arithmetic in SQLite

SQLite stores dates as strings but has functions to treat them as numbers.

```sql
-- Days between two dates
SELECT julianday('2011-12-09') - julianday('2011-01-01') AS days_diff;
-- → 342.0

-- Days since a customer's last purchase
SELECT
    customer_id,
    CAST(julianday('2011-12-09') - julianday(MAX(invoice_date))
         AS INTEGER) AS recency_days
FROM transactions
GROUP BY customer_id;
```

`julianday()` returns days-since-a-far-past-date. Subtract two → interval in days.

## String functions for date bucketing

Because our dates are ISO 8601 strings, chopping them with `substr` gives us instant bucketing:

```sql
substr('2011-12-09 12:50:00', 1, 4)   -- '2011'         year
substr('2011-12-09 12:50:00', 1, 7)   -- '2011-12'      year-month
substr('2011-12-09 12:50:00', 1, 10)  -- '2011-12-09'   date only
substr('2011-12-09 12:50:00', 12, 2)  -- '12'           hour

-- Monthly revenue trend
SELECT substr(invoice_date, 1, 7) AS month,
       SUM(line_total) AS revenue
FROM transactions
GROUP BY month
ORDER BY month;
```

## Weekday extraction

```sql
strftime('%w', invoice_date)  -- 0 = Sunday, 6 = Saturday
```

Weekend detection: `strftime('%w', invoice_date) IN ('0', '6')`.

## CAST — explicit type conversion

```sql
CAST(3.7 AS INTEGER)      -- 3 (truncates)
CAST('42' AS INTEGER)     -- 42
CAST(price AS TEXT)       -- '1.99'
```

Use it when SQLite's implicit type juggling isn't what you want.

## JOINs (bonus — we didn't use them because we chose a wide table, but you need to know)

```sql
-- INNER JOIN: only rows with matches on both sides
SELECT c.name, o.order_date
FROM customers c
INNER JOIN orders o ON o.customer_id = c.id;

-- LEFT JOIN: all rows from left, NULL where no match
SELECT c.name, o.order_date
FROM customers c
LEFT JOIN orders o ON o.customer_id = c.id;
```

Real projects on normalized data use JOINs constantly. Learn them next.

---

# 7. SQLAlchemy patterns

SQLAlchemy is Python's most popular database library. Two personas:
- **Core** — SQL-first, gives you an engine, transactions, and safe query execution. What we used.
- **ORM** — maps DB tables to Python classes. Powerful, but a larger commitment.

## The Engine

An **Engine** is SQLAlchemy's abstraction for "the database" — a factory that creates connections, plus a connection pool.

```python
from sqlalchemy import create_engine
engine = create_engine("sqlite:///data/processed/retail.db")
```

Create it *once*, hand it to anything that needs the database.

## Connection strings

Universal shape: `dialect+driver://user:password@host:port/database`

| DB | URL |
|---|---|
| SQLite (file) | `sqlite:///data/retail.db` |
| SQLite (in-memory) | `sqlite:///:memory:` |
| PostgreSQL | `postgresql+psycopg://user:pass@localhost:5432/mydb` |
| MySQL | `mysql+pymysql://user:pass@localhost/mydb` |

Same Python code works across all of them — SQLAlchemy translates. Change the URL, migrate the database.

## The `sqlite:///` triple-slash

- `sqlite://` — the scheme
- `/` — the host (empty; SQLite has no server)
- `data/processed/retail.db` — path

Absolute path on Unix: `sqlite:////absolute/path` (four slashes; the extra `/` is the leading absolute-path slash).

## Transactions — `engine.begin()` vs `engine.connect()`

A **transaction** is an atomic group of DB operations. Either all commit or all roll back.

| Method | Behavior | Use when |
|---|---|---|
| `engine.connect()` | No auto-transaction | Read-only queries |
| `engine.begin()` | Opens in a transaction | Any writes (commits on success, rolls back on exception) |

**Rule of thumb:** if you're changing data, use `.begin()`.

```python
# Read
with engine.connect() as conn:
    result = conn.execute(text("SELECT COUNT(*) FROM transactions"))
    count = result.scalar_one()

# Write (atomic — either both statements commit, or both roll back)
with engine.begin() as conn:
    conn.execute(text("DELETE FROM t WHERE id = :id"), {"id": 42})
    conn.execute(text("INSERT INTO audit_log ..."))
```

## `text()` — wrapping raw SQL

```python
from sqlalchemy import text
conn.execute(text("SELECT COUNT(*) FROM transactions"))
```

SQLAlchemy refuses to execute raw strings without `text()` — a safety guard against accidental SQL injection.

## Bind parameters — safe interpolation

**NEVER** build SQL by string concatenation with user input:

```python
# TERRIBLE — SQL injection waiting to happen
query = f"SELECT * FROM users WHERE name = '{user_input}'"
```

**Use bind parameters:**

```python
# GOOD
conn.execute(
    text("SELECT * FROM users WHERE name = :name"),
    {"name": user_input}
)
```

SQLAlchemy substitutes the value safely — quoting, escaping, type-checking. Also works with `pd.read_sql`:

```python
df = pd.read_sql(
    text("SELECT * FROM transactions WHERE country = :country"),
    engine,
    params={"country": "United Kingdom"}
)
```

## Fetching results

```python
result = conn.execute(text("SELECT * FROM t LIMIT 5"))

# Single value
value = conn.execute(text("SELECT COUNT(*) FROM t")).scalar_one()

# Single row
row = result.fetchone()

# All rows as list of tuples
rows = result.fetchall()

# All rows as list of dicts (with column names)
dicts = result.mappings().all()
```

## Executing a `.sql` file

If your SQL file has multiple statements separated by semicolons:

```python
sql_text = Path("sql/schema.sql").read_text()
statements = [s.strip() for s in sql_text.split(";") if s.strip()]

with engine.begin() as conn:
    for stmt in statements:
        conn.execute(text(stmt))
```

**Gotchas we hit** (see [§12](#12-real-world-gotchas-we-hit)):
- SQLAlchemy scans comments for `:name` — keep bind param references out of comments
- Some statements accept params, some don't — pass only when needed
- SQLite views can't have bind parameters

---

# 8. pandas ↔ SQL bridge

Two methods do most of the heavy lifting.

## `pd.read_sql()` — SQL results into a DataFrame

```python
import pandas as pd
from sqlalchemy import create_engine

engine = create_engine("sqlite:///data/processed/retail.db")

df = pd.read_sql(
    "SELECT country, SUM(line_total) AS revenue FROM transactions GROUP BY country",
    engine
)
```

Returns a DataFrame — now you have SQL's speed *and* pandas' analytical power.

With bind parameters:

```python
df = pd.read_sql(
    text("SELECT * FROM transactions WHERE country = :country"),
    engine,
    params={"country": "United Kingdom"}
)
```

## `df.to_sql()` — DataFrame into a table

```python
df.to_sql(
    name="transactions",
    con=engine,
    if_exists="append",
    index=False,
    chunksize=1_000,
    method="multi",
)
```

**`if_exists` options:**

| Value | Behavior |
|---|---|
| `"fail"` | Raise error if table exists |
| `"replace"` | Drop the table and let pandas recreate it (**loses your schema!**) |
| `"append"` | Insert into existing table |

**Warning about `"replace"`:** it wipes your carefully-designed schema and lets pandas invent one from DataFrame dtypes. Almost never what you want. Use `"append"` after you've applied your own `CREATE TABLE`.

## Fast bulk inserts — `chunksize` and `method="multi"`

**`chunksize`** — how many rows per batch. Without it, pandas tries to insert all rows in one giant statement.

**`method="multi"`** — one INSERT per batch with many `VALUES` tuples instead of one INSERT per row.

```python
# Default: one INSERT per row (SLOW)
INSERT INTO t VALUES (?, ?);  -- row 1
INSERT INTO t VALUES (?, ?);  -- row 2
...

# method="multi": one INSERT per chunk (10-100x faster)
INSERT INTO t VALUES (?, ?), (?, ?), (?, ?), ...;
```

**The SQLite parameter-limit trap:** SQLite caps host parameters at 32,766 per statement. Formula:

```
chunksize × num_columns ≤ 32,766
```

For 9 columns: safe chunksize ≤ ~3,600. We used 1,000 for headroom.

Combined trade-off:

```python
# Bad: massive INSERT, hits parameter limit
chunksize=100_000, method="multi"

# Bad: chunksize too small, per-row overhead dominates
chunksize=10, method="multi"

# Good: fast and safe
chunksize=1_000, method="multi"
```

## Handy pandas idioms for ETL

```python
# Combine multiple DataFrames vertically
combined = pd.concat([df1, df2, df3], ignore_index=True)

# Drop rows with any nulls in a specific column
df = df.dropna(subset=['customer_id'])

# Filter rows
df = df[df['quantity'] > 0]
df = df[~df['invoice'].str.startswith('C')]        # ~ is boolean NOT

# Cast column type
df['customer_id'] = df['customer_id'].astype('int64')

# Convert datetime to string
df['invoice_date'] = df['invoice_date'].dt.strftime('%Y-%m-%d %H:%M:%S')

# Create derived column
df['line_total'] = (df['quantity'] * df['price']).round(2)

# Reorder / subset columns
df = df[['col1', 'col2', 'col3']]

# Value counts
df['country'].value_counts().head(10)

# Group + aggregate
df.groupby('customer_id')['line_total'].sum()
```

---

# 9. Python engineering foundations

## Packages and `__init__.py`

- **Module** = a single `.py` file
- **Package** = a folder of modules, marked by an `__init__.py`

```
src/
├── __init__.py     ← makes src/ a package (can be empty)
├── extract.py
├── transform.py
└── load.py
```

`__init__.py` runs the first time the package is imported. Usually empty or a short docstring:

```python
"""Customer churn ETL and modeling package."""
```

Once `src/` is a package, imports work from anywhere in the project:

```python
from src.extract import load_raw_excel
from src.transform import transform
```

## `python -m package.module` vs `python path/to/file.py`

Different behavior — matters more than you'd think.

**`python src/run_etl.py`**
- Runs the file as a *script*
- `src/` is not recognized as a package
- `from src.extract import ...` **fails** with `ModuleNotFoundError`

**`python -m src.run_etl`**
- Runs the module *inside its package context*
- `src/` is recognized as a package
- All internal imports work

**Rule:** if your file has any `from src.X import Y` imports, run it with `-m`.

## Logging (never `print()`)

### Configure once, at the entry point

```python
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
```

### Per-module logger

```python
# Top of every module
import logging
logger = logging.getLogger(__name__)

def load_raw_excel(path):
    logger.info("Reading Excel workbook: %s", path)
```

`__name__` becomes `"src.extract"` → every log line self-labels its origin. When we later debug, we know which module said what.

### Log levels

| Level | When to use |
|---|---|
| `DEBUG` | Detailed diagnostic info (variable dumps, intermediate state) |
| `INFO` | Normal operational events ("Loaded 780k rows") |
| `WARNING` | Something unexpected but not broken |
| `ERROR` | Something broke but the app can continue |
| `CRITICAL` | About to die |

### `print()` vs `logger.info()`

| `print()` | `logger.info()` |
|---|---|
| Anonymous | Self-labeled with module + level |
| Always fires | Filterable by level |
| Only stdout | Can route to files, syslog, cloud services |
| No timestamp | Timestamped automatically |

### Lazy string formatting

```python
# GOOD — args formatted only if the log level fires
logger.info("Loaded %d rows from %s", n, path)

# BAD — string built even if the message would be filtered out
logger.info(f"Loaded {n} rows from {path}")
```

Small optimization, universal habit.

### `logger.exception()`

Automatically includes the full stack trace:

```python
try:
    run_pipeline()
except Exception:
    logger.exception("Pipeline failed")   # logs message + full traceback
    return 1
```

## Type hints

Not enforced at runtime, but:
- IDE autocomplete becomes accurate
- Static checkers (mypy) catch bugs
- Documents intent

```python
from pathlib import Path
import pandas as pd

def load_raw_excel(path: Path = RAW_XLSX_PATH) -> pd.DataFrame:
    ...

def build_engine(db_path: Path) -> Engine:
    ...
```

Common types:

```python
def f(name: str,                        # a string
      count: int,                        # an integer
      price: float,                      # a float
      is_active: bool,                   # a boolean
      tags: list[str],                   # a list of strings
      config: dict[str, int],            # dict mapping str→int
      maybe_name: str | None,            # str or None (Python 3.10+)
      ) -> None:                         # no return
    ...
```

## Docstrings

Every module, class, and function gets one:

```python
def transform(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply all cleaning rules and return a schema-ready DataFrame.

    Rules are run in order; each drops rows and logs a diff.
    Raises AssertionError if quality gates fail.
    """
```

Docstrings become:
- IDE hover tooltips
- `help(function_name)` output
- Auto-generated documentation

## PEP 8 — Python's style guide

Highlights:

| Rule | Example |
|---|---|
| 4 spaces per indent, never tabs | `    if x:` |
| Lines ≤ 79 chars (or 100 in modern codebases) | wrap long lines |
| `snake_case` for functions & variables | `def load_data():` |
| `UPPER_CASE` for constants | `DEFAULT_PORT = 5432` |
| `CamelCase` for classes | `class TransactionLoader:` |
| Two blank lines between top-level defs | breathing room |
| Imports grouped: stdlib / 3rd-party / local | see below |

```python
# 1. Standard library
import logging
from pathlib import Path

# 2. Third-party
import pandas as pd
from sqlalchemy import create_engine

# 3. Local
from src.extract import load_raw_excel
```

Blank line between groups. `black` and `ruff` auto-format most of this — install one and forget about style.

## `sys.exit()` in `main()`

Command-line programs return an **exit code**: 0 for success, non-zero for failure. Shells and CI systems use this.

```python
import sys

def main() -> int:
    try:
        run_pipeline()
    except Exception:
        logger.exception("Failed")
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

Without this, crashes can silently return 0 and CI thinks the build succeeded.

## `if __name__ == "__main__":`

Every Python file has a `__name__` variable:
- Run directly with `python file.py` → `__name__ == "__main__"`
- Imported by other code → `__name__ == "file"` (the module name)

The idiom means: **"only run this if the file is executed directly, not if it's imported."** Lets you import functions from a script without triggering side effects.

## Dataclasses — for holding data

```python
from dataclasses import dataclass

@dataclass
class ModelResult:
    name: str
    pipeline: Pipeline
    metrics: dict
    confusion: np.ndarray
```

Auto-generates `__init__`, `__repr__`, equality, etc. Perfect for grouping related data instead of passing 5 separate arguments.

## Constants at the top

Configuration and paths as module-level constants:

```python
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "processed" / "retail.db"
TABLE_NAME = "transactions"
```

Anyone reading the file sees the config immediately. Easy to override for tests.

---

# 10. Debugging methodology

The single most valuable engineering skill after "write code that runs."

## How to read a stack trace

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

1. **Last line** = error type + message. Start here.
2. **`[SQL: ...]`** or other context. Invaluable.
3. **Frames bottom-to-top** = the call chain. Bottom frame is where the error was raised.
4. **Your first "own code" frame** is your best clue. Ignore library-internal frames.

## The 5-step debugging reflex

When you see any error:

1. **Don't panic**, don't scroll away
2. Read the bottom line first
3. Find your topmost frame (a file in *your* project)
4. Read that line of your code
5. Ask: "what does the error message say is wrong with this line?"

Nine times out of ten, that's enough.

## Environment mismatches from paths

Look at the paths in stack frames — they reveal which Python is running:

```
File c:\Users\eveli\AppData\Local\Programs\Python\Python313\Lib\site-packages\pandas\...
```

That path tells you the code ran under the **global Python**, not your `.venv`. If a package is missing or wrong version, this is your clue.

## The debugging log

Keep a mental (or literal) list of gotchas you've hit. Each one appears again — sometimes years later. The reflex to think *"I've seen an error like this — let me search for that specific message"* saves hours.

## Google efficiently

- Search the **exact error message** in quotes
- Include the library name: `sqlite3 "too many SQL variables"`
- Prefer StackOverflow / GitHub issues over generic tutorials
- Filter by date if the API has evolved (SQLAlchemy has, a lot)

---

# 11. Data quality & defensive programming

## `assert` for data invariants

```python
def _assert_quality(df):
    assert len(df) > 100_000, f"Suspiciously few clean rows: {len(df)}"
    assert df["customer_id"].isna().sum() == 0, "customer_id still has NaN"
    assert (df["quantity"] > 0).all(), "quantity has non-positive values"
    assert (df["price"] > 0).all(), "price has non-positive values"
    assert df["invoice_date"].notna().all(), "invoice_date has nulls"
```

**Where to put quality gates:**
- After transform, before load (catch dirty data before it hits the DB)
- After load, as a verification
- At the top of long computations (fail early)

**`assert` vs `raise`:**
- `assert` — for debugging invariants. Can be stripped with `python -O`. Fine for pipelines that always run in dev.
- `raise ValueError("...")` — for production code that must enforce regardless of flags.

## Fail-fast on missing inputs

```python
if not path.exists():
    raise FileNotFoundError(
        f"Raw data file not found at {path}. "
        "Run `python src/download_data.py` first."
    )
```

Loud, helpful, actionable. Better than a cryptic pandas error 15 seconds later.

## `NOT NULL` in the schema

The schema is the last line of defense. Even if Python misses a bug, `NOT NULL` rejects garbage:

```sql
customer_id INTEGER NOT NULL,
invoice_date TEXT NOT NULL
```

## Structured logging as an audit trail

Every step logs what it did:

```
Reading Excel workbook: /path/to/file
Combined shape: 1067371 rows x 8 columns
Starting transform on 1067371 raw rows
  drop missing customer_id     -> removed 243007 rows (22.77%)
  drop cancellation invoices   -> removed  18744 rows (2.27%)
  ...
Quality gate passed: 779425 rows, 5878 unique customers
Inserting 779425 rows into transactions
Insert complete
Verification: 779425 rows across 5878 unique customers
```

Reading these logs, you can retrace exactly what happened — invaluable for debugging weeks later.

---

# 12. Real-world gotchas we hit

Compiled here for future reference — every one of these will bite you again.

## SQLite host-parameter limit

**Error:** `sqlite3.OperationalError: too many SQL variables`

**Cause:** `chunksize × ncols > 32,766` when using `method="multi"`.

**Fix:** `chunksize ≤ 32,766 / ncols`. For 9 columns → use 1,000 or 2,000.

## `float64` for missing customer IDs

**Symptom:** `customer_id` came out of `pd.read_excel` as `float64` instead of `int64`.

**Cause:** NumPy's traditional `int64` type doesn't support `NaN`. When pandas sees NaN in the column, it silently upcasts to `float64`.

**Fix:** drop the NaN rows, THEN cast to `int64`:

```python
df = df.dropna(subset=["customer_id"])
df["customer_id"] = df["customer_id"].astype("int64")
```

**Alternative:** use pandas' newer nullable `Int64` type (capital I), which supports missing values.

## VSCode Jupyter picking the wrong kernel

**Symptom:** `ModuleNotFoundError` in Jupyter even though the package is installed in `.venv`.

**Cause:** VSCode auto-picked a different Python (global install, another project's venv).

**Debug:** put `import sys; print(sys.executable)` in a cell. The path reveals which Python is running.

**Fix:** register your venv as a named kernel:

```powershell
.venv\Scripts\python.exe -m ipykernel install --user --name notsure-venv --display-name "Python (notsure .venv)"
```

Then in VSCode: kernel picker → "Select Another Kernel" → "Jupyter Kernel" → pick "Python (notsure .venv)".

## SQLAlchemy parses `:name` inside comments

**Error:** `A value is required for bind parameter 'cutoff_date'` — but the SQL statement has no `:cutoff_date` in it, only in a comment.

**Cause:** SQLAlchemy scans for bind param references *everywhere*, including inside `--` comments.

**Fix:** don't put `:name`-style references inside SQL comments. Or, strip comments before executing.

## Cannot pass params to a statement with zero placeholders

**Error:** `Incorrect number of bindings supplied. The current statement uses 0, and there are 2 supplied.`

**Cause:** SQLAlchemy 2.x + SQLite reject a params dict when the statement doesn't reference any of them.

**Fix:** pass params only to statements that need them.

## SQLite: parameters aren't allowed in views

**Error:** `sqlite3.OperationalError: parameters are not allowed in views`

**Cause:** SQLite's `CREATE VIEW` cannot use bind parameters — views are stored as static SQL.

**Fix:** either interpolate values as strings (careful with SQL injection) or use a plain query with `WHERE` instead of a view.

## `python file.py` vs `python -m package.module`

**Symptom:** `ModuleNotFoundError: No module named 'src'` when running a file directly.

**Cause:** `python file.py` doesn't add the project root to `sys.path`. `from src.extract import ...` fails.

**Fix:** run with `python -m src.run_etl` from the project root.

## Excel dates confused as floats

**Symptom:** `InvoiceDate` came out as a weird float number in some readers.

**Cause:** Excel stores dates as days-since-1900. Some readers preserve this instead of converting.

**Fix:** `pandas.read_excel` handles this correctly by default. If you see numeric dates, wrap with `pd.to_datetime(col, unit='D', origin='1899-12-30')`.

## Forgetting to update `requirements.txt`

**Symptom:** you install a new package with `pip install`, everything works, but the reproducibility contract is now broken. Next fresh setup will miss the package.

**Fix:** after any `pip install`, immediately run `pip freeze > requirements.txt`.

---

# 13. Cheat sheets

## SQL essentials

```sql
-- Standard query shape
SELECT   col1, col2, AGG(col3) AS name
FROM     table
WHERE    row_condition
GROUP BY col1, col2
HAVING   aggregate_condition
ORDER BY col1 DESC
LIMIT    n;

-- Aggregates
COUNT(*), COUNT(DISTINCT col), SUM(col), AVG(col), MIN(col), MAX(col)

-- CTE for readability
WITH tmp AS (SELECT ...) SELECT ... FROM tmp;

-- SQLite date helpers
substr(date_col, 1, 7)                        -- year-month
julianday(a) - julianday(b)                   -- days between
strftime('%w', date_col)                      -- day of week (0=Sun)
CAST(x AS INTEGER)                            -- drop decimals

-- Filtering
WHERE col IN ('a', 'b')
WHERE col BETWEEN 1 AND 10
WHERE col LIKE 'C%'
WHERE col IS NULL
```

## pandas ↔ SQL

```python
from sqlalchemy import create_engine, text
engine = create_engine("sqlite:///data/processed/retail.db")

# Read into DataFrame
df = pd.read_sql("SELECT * FROM t LIMIT 10", engine)
df = pd.read_sql(text("SELECT * FROM t WHERE x = :x"), engine, params={"x": 42})

# Write from DataFrame
df.to_sql("t", engine, if_exists="append", index=False,
          chunksize=1_000, method="multi")

# Raw query in a transaction
with engine.begin() as conn:
    conn.execute(text("DELETE FROM t WHERE id = :id"), {"id": 42})

# Single scalar
with engine.connect() as conn:
    n = conn.execute(text("SELECT COUNT(*) FROM t")).scalar_one()
```

## Pipeline setup (for a new project)

```powershell
# One-time
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install pandas sqlalchemy openpyxl jupyter matplotlib seaborn
pip freeze > requirements.txt

# Every new terminal
.\.venv\Scripts\Activate.ps1

# Run the pipeline
python -m src.run_etl
```

## Reading a stack trace

1. Bottom line = the error itself
2. Any `[SQL: ...]` block = the failed query
3. Bottom-most frame = where it was raised
4. Topmost frame in *your* code = where to fix
5. Google the exact error message in quotes

## Python file template

```python
"""
One-line summary of what this module does.

More detail if warranted.
"""

import logging
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOME_CONSTANT = "value"


def public_function(x: int) -> str:
    """One-line description. Longer note if needed."""
    ...


def _private_helper(...):
    ...


def main() -> int:
    logging.basicConfig(level=logging.INFO, ...)
    try:
        ...
    except Exception:
        logger.exception("Failed")
        return 1
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
```

---

## What to review to level up

- Read the [SQLAlchemy 2.0 tutorial](https://docs.sqlalchemy.org/en/20/tutorial/) once end-to-end
- Read the [pandas "10 minutes to pandas"](https://pandas.pydata.org/docs/user_guide/10min.html)
- Learn `dbt` — the modern SQL-first transformation framework
- Learn Postgres well — everything you know about SQLite applies, plus JSON, window functions, arrays
- Practice with a real API extract (not just files) — try `requests` against a public API and shove the results in a DB
- Read a real ETL codebase — Airflow's example DAGs, or any large open-source data project
