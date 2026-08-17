"""
Feature engineering for churn prediction.

Builds a per-customer feature table with the churn label attached and
writes it to the `features` table in retail.db.

Time-window design (locked):
    Data range:        2009-12-01 -> 2011-12-09
    Cutoff date:       2011-09-09      (last day of observation window)
    Prediction window: 2011-09-10 -> 2011-12-09    (90 days)
    Population:        country = 'United Kingdom'
                       AND >=1 purchase in observation window
    Label rule:        is_churned = 1 IF customer made zero purchases
                                   in the prediction window ELSE 0

Feature list (12 columns + label):
    Base (SQL, from sql/features.sql):
        recency_days, frequency, monetary_total, monetary_avg_per_invoice,
        tenure_days, days_since_first_purchase, avg_basket_size
    Derived (Python):
        is_single_purchase        - 1 if frequency == 1
        unique_products           - distinct stock_codes bought
        weekend_order_ratio       - fraction of invoices on Sat/Sun
        avg_days_between_orders   - mean gap between consecutive invoices
                                    (NaN for single-purchase customers)
    Label:
        is_churned                - 0/1

Leakage prevention:
    Every feature is computed from data with invoice_date <= cutoff_date.
    The label uses data with invoice_date > cutoff_date. Two disjoint
    windows; nothing can cross-contaminate.

Usage:
    python -m src.features
"""

import logging
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "processed" / "retail.db"
FEATURES_SQL_PATH = PROJECT_ROOT / "sql" / "features.sql"

CUTOFF_DATE = "2011-09-09"
PREDICTION_WINDOW_END = "2011-12-09"      # cutoff + 90 days (inclusive end of data)
COUNTRY = "United Kingdom"
FEATURES_TABLE = "features"


# ---------------------------------------------------------------------------
# Base features via SQL
# ---------------------------------------------------------------------------
def load_base_features(engine: Engine) -> pd.DataFrame:
    """Run sql/features.sql — returns 7 base features per customer."""
    logger.info("Loading base features via SQL...")
    sql = FEATURES_SQL_PATH.read_text()
    df = pd.read_sql(
        text(sql),
        engine,
        params={"cutoff_date": CUTOFF_DATE, "country": COUNTRY},
    )
    logger.info("  base features: %d customers x %d columns", *df.shape)
    return df


# ---------------------------------------------------------------------------
# Derived features via Python/pandas
# ---------------------------------------------------------------------------
def load_customer_invoices(engine: Engine) -> pd.DataFrame:
    """
    One row per (customer, invoice). Includes invoice_date for computing
    weekend ratio and gap-between-orders.
    """
    logger.info("Loading customer-invoice pairs for derived features...")
    sql = """
        SELECT
            customer_id,
            invoice,
            MIN(invoice_date) AS invoice_date
        FROM transactions
        WHERE invoice_date <= :cutoff_date
          AND country = :country
        GROUP BY customer_id, invoice
    """
    df = pd.read_sql(
        text(sql),
        engine,
        params={"cutoff_date": CUTOFF_DATE, "country": COUNTRY},
    )
    df["invoice_date"] = pd.to_datetime(df["invoice_date"])
    logger.info("  loaded %d customer-invoice rows", len(df))
    return df


def load_unique_products(engine: Engine) -> pd.DataFrame:
    """One column: unique_products count per customer."""
    logger.info("Loading unique product counts...")
    sql = """
        SELECT
            customer_id,
            COUNT(DISTINCT stock_code) AS unique_products
        FROM transactions
        WHERE invoice_date <= :cutoff_date
          AND country = :country
        GROUP BY customer_id
    """
    df = pd.read_sql(
        text(sql),
        engine,
        params={"cutoff_date": CUTOFF_DATE, "country": COUNTRY},
    )
    logger.info("  loaded %d rows", len(df))
    return df


def compute_derived_features(invoices: pd.DataFrame) -> pd.DataFrame:
    """
    Given customer-invoice rows, compute:
      - weekend_order_ratio  (fraction of invoices on Sat or Sun)
      - avg_days_between_orders  (mean gap between consecutive invoices,
                                  NaN if only one invoice)
    Returns DataFrame indexed by customer_id.
    """
    logger.info("Computing derived features in pandas...")

    # Sort within each customer so gap-computation is well-defined.
    invoices = invoices.sort_values(["customer_id", "invoice_date"])

    # ---- weekend_order_ratio ----
    # dayofweek: Monday=0 ... Sunday=6. Weekend = {5, 6}.
    invoices["is_weekend"] = invoices["invoice_date"].dt.dayofweek.isin([5, 6])
    weekend_ratio = (
        invoices.groupby("customer_id")["is_weekend"].mean().round(3)
        .rename("weekend_order_ratio")
    )

    # ---- avg_days_between_orders ----
    # Within each customer, take diffs of consecutive invoice_dates.
    # First invoice of each customer becomes NaT (no previous) — .mean() ignores.
    invoices["prev_date"] = invoices.groupby("customer_id")["invoice_date"].shift(1)
    invoices["gap_days"] = (
        invoices["invoice_date"] - invoices["prev_date"]
    ).dt.days
    avg_gap = (
        invoices.groupby("customer_id")["gap_days"].mean().round(1)
        .rename("avg_days_between_orders")
    )

    derived = pd.concat([weekend_ratio, avg_gap], axis=1).reset_index()
    logger.info("  derived features shape: %d x %d", *derived.shape)
    return derived


# ---------------------------------------------------------------------------
# Churn label via SQL
# ---------------------------------------------------------------------------
def compute_labels(engine: Engine, active_customer_ids: pd.Series) -> pd.DataFrame:
    """
    For every customer in `active_customer_ids`, return is_churned:
      0 if they made at least one purchase in the prediction window,
      1 otherwise.

    The prediction window is CUTOFF_DATE (exclusive) to PREDICTION_WINDOW_END.
    """
    logger.info("Computing churn labels from prediction window...")

    sql = """
        SELECT DISTINCT customer_id
        FROM transactions
        WHERE invoice_date > :cutoff_date
          AND invoice_date <= :prediction_end
          AND country = :country
    """
    active_in_window = pd.read_sql(
        text(sql),
        engine,
        params={
            "cutoff_date": CUTOFF_DATE,
            "prediction_end": PREDICTION_WINDOW_END,
            "country": COUNTRY,
        },
    )
    purchased_ids = set(active_in_window["customer_id"])

    labels = pd.DataFrame({"customer_id": active_customer_ids})
    labels["is_churned"] = (~labels["customer_id"].isin(purchased_ids)).astype("int64")

    churn_rate = labels["is_churned"].mean()
    logger.info("  churn rate: %.1f%% (%d of %d customers)",
                churn_rate * 100,
                int(labels["is_churned"].sum()),
                len(labels))
    return labels


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------
def build_features(engine: Engine) -> pd.DataFrame:
    """Orchestrator: pulls all pieces together into one wide DataFrame."""
    base = load_base_features(engine)
    invoices = load_customer_invoices(engine)
    unique_products = load_unique_products(engine)
    derived = compute_derived_features(invoices)
    labels = compute_labels(engine, base["customer_id"])

    # Merge everything on customer_id. `how="left"` from base so any customer
    # without a derived row (shouldn't happen) still appears with NaN.
    df = (
        base
        .merge(unique_products, on="customer_id", how="left")
        .merge(derived, on="customer_id", how="left")
        .merge(labels, on="customer_id", how="left")
    )

    # Explicit column order — matches the docstring, keeps the DB schema tidy.
    ordered = [
        "customer_id",
        "recency_days", "frequency",
        "monetary_total", "monetary_avg_per_invoice",
        "tenure_days", "days_since_first_purchase",
        "avg_basket_size", "unique_products",
        "weekend_order_ratio", "avg_days_between_orders",
        "is_churned",
    ]
    # is_single_purchase is derived from frequency; add it here.
    df["is_single_purchase"] = (df["frequency"] == 1).astype("int64")
    ordered.insert(ordered.index("is_churned"), "is_single_purchase")

    df = df[ordered]
    logger.info("Final features table: %d customers x %d columns", *df.shape)
    return df


def save_features(df: pd.DataFrame, engine: Engine) -> None:
    """Drop-and-replace the features table with the new content."""
    logger.info("Writing features table to database...")
    df.to_sql(
        FEATURES_TABLE,
        engine,
        if_exists="replace",     # small enough table, replace is fine
        index=False,
        chunksize=1_000,
        method="multi",
    )
    logger.info("  wrote %d rows to `%s`", len(df), FEATURES_TABLE)


def verify(engine: Engine) -> None:
    """Read the table back and print a summary."""
    with engine.connect() as conn:
        total = conn.execute(
            text(f"SELECT COUNT(*) FROM {FEATURES_TABLE}")
        ).scalar_one()
        churned = conn.execute(
            text(f"SELECT SUM(is_churned) FROM {FEATURES_TABLE}")
        ).scalar_one()
    logger.info("Verification: %d rows in `%s`, %d churned (%.1f%%)",
                total, FEATURES_TABLE, churned, churned / total * 100)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    try:
        engine = create_engine(f"sqlite:///{DB_PATH}", future=True)
        df = build_features(engine)
        save_features(df, engine)
        verify(engine)
    except Exception:
        logger.exception("Feature build failed")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
