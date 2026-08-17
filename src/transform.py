"""
Transform step of the ETL pipeline.

Applies cleaning rules to the raw DataFrame produced by extract.py
and returns a DataFrame whose columns match the target SQLite schema.

Cleaning rules (applied in order):
    1. Rename columns to snake_case to match the schema.
    2. Drop rows with a missing customer_id.
    3. Drop cancellations (invoice numbers starting with 'C').
    4. Drop rows with non-positive quantity.
    5. Drop rows with non-positive price.
    6. Drop exact duplicate rows.
    7. Cast customer_id from float64 to int64.
    8. Convert invoice_date to ISO 8601 string (SQLite stores dates as TEXT).
    9. Add a precomputed line_total column (quantity * price).

Each rule is a small function so it can be reviewed, understood, and
tested in isolation. The public entry point is `transform(df)`.
"""

import logging

import pandas as pd

logger = logging.getLogger(__name__)


# Mapping from the raw Excel column names to snake_case SQL column names.
COLUMN_RENAMES = {
    "Invoice": "invoice",
    "StockCode": "stock_code",
    "Description": "description",
    "Quantity": "quantity",
    "InvoiceDate": "invoice_date",
    "Price": "price",
    "Customer ID": "customer_id",
    "Country": "country",
}


def _log_drop(df_before: pd.DataFrame, df_after: pd.DataFrame, reason: str) -> None:
    """Emit a log line showing how many rows a cleaning step removed."""
    dropped = len(df_before) - len(df_after)
    pct = dropped / len(df_before) * 100 if len(df_before) else 0
    logger.info("  drop %-30s -> removed %7d rows (%.2f%%)", reason, dropped, pct)


def _rename_columns(df: pd.DataFrame) -> pd.DataFrame:
    return df.rename(columns=COLUMN_RENAMES)


def _drop_missing_customer(df: pd.DataFrame) -> pd.DataFrame:
    before = df
    df = df.dropna(subset=["customer_id"])
    _log_drop(before, df, "missing customer_id")
    return df


def _drop_cancellations(df: pd.DataFrame) -> pd.DataFrame:
    before = df
    # Cancellations in this dataset have invoice numbers starting with 'C'.
    df = df[~df["invoice"].astype(str).str.startswith("C")]
    _log_drop(before, df, "cancellation invoices")
    return df


def _drop_non_positive_quantities(df: pd.DataFrame) -> pd.DataFrame:
    before = df
    df = df[df["quantity"] > 0]
    _log_drop(before, df, "quantity <= 0")
    return df


def _drop_non_positive_prices(df: pd.DataFrame) -> pd.DataFrame:
    before = df
    df = df[df["price"] > 0]
    _log_drop(before, df, "price <= 0")
    return df


def _drop_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    before = df
    df = df.drop_duplicates()
    _log_drop(before, df, "exact duplicate rows")
    return df


def _cast_types(df: pd.DataFrame) -> pd.DataFrame:
    """
    Now that we've dropped missing customer_ids, we can safely cast the
    column to int64. Also normalize invoice_date to ISO 8601 strings so
    SQLite stores them consistently and they sort correctly as text.
    """
    df = df.copy()
    df["customer_id"] = df["customer_id"].astype("int64")
    df["invoice_date"] = df["invoice_date"].dt.strftime("%Y-%m-%d %H:%M:%S")
    df["invoice"] = df["invoice"].astype(str)
    df["stock_code"] = df["stock_code"].astype(str)
    return df


def _add_line_total(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["line_total"] = (df["quantity"] * df["price"]).round(2)
    return df


def _assert_quality(df: pd.DataFrame) -> None:
    """
    Data-quality gate. Raises AssertionError if any invariant is violated.
    Better to fail here than to load garbage into the database.
    """
    assert len(df) > 100_000, f"Suspiciously few clean rows: {len(df)}"
    assert df["customer_id"].isna().sum() == 0, "customer_id still has NaN"
    assert (df["quantity"] > 0).all(), "quantity has non-positive values"
    assert (df["price"] > 0).all(), "price has non-positive values"
    assert df["invoice_date"].notna().all(), "invoice_date has nulls"
    logger.info("Quality gate passed: %d rows, %d unique customers",
                len(df), df["customer_id"].nunique())


def transform(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply all cleaning rules, in order, and return a schema-ready DataFrame.
    """
    logger.info("Starting transform on %d raw rows", len(df))

    df = _rename_columns(df)
    df = _drop_missing_customer(df)
    df = _drop_cancellations(df)
    df = _drop_non_positive_quantities(df)
    df = _drop_non_positive_prices(df)
    df = _drop_duplicates(df)
    df = _cast_types(df)
    df = _add_line_total(df)

    _assert_quality(df)

    # Return only the columns that match the target schema, in schema order.
    schema_columns = [
        "invoice", "stock_code", "description", "quantity", "price",
        "invoice_date", "customer_id", "country", "line_total",
    ]
    return df[schema_columns]
