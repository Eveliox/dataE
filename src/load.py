"""
Load step of the ETL pipeline.

Creates (or recreates) the target SQLite database using sql/schema.sql,
then inserts the cleaned DataFrame produced by transform.py into the
transactions table.

Idempotency: sql/schema.sql starts with `DROP TABLE IF EXISTS`, so
running the pipeline repeatedly always produces a fresh, correct table.
"""

import logging
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "processed" / "retail.db"
SCHEMA_PATH = PROJECT_ROOT / "sql" / "schema.sql"
TABLE_NAME = "transactions"


def build_engine(db_path: Path = DB_PATH) -> Engine:
    """
    Create a SQLAlchemy engine pointing at a local SQLite database file.
    The file is created automatically the first time we write to it.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)

    # future=True opts into SQLAlchemy 2.0 behavior (already the default in 2.x
    # but explicit is better than implicit).
    url = f"sqlite:///{db_path}"
    logger.info("Building SQLAlchemy engine: %s", url)
    return create_engine(url, future=True)


def apply_schema(engine: Engine, schema_path: Path = SCHEMA_PATH) -> None:
    """
    Execute every statement in sql/schema.sql against the database.
    """
    logger.info("Applying schema from %s", schema_path)
    ddl = schema_path.read_text()

    # SQLite's driver executes one statement per call; split on semicolons.
    statements = [s.strip() for s in ddl.split(";") if s.strip()]

    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))

    logger.info("Schema applied (%d statements)", len(statements))


def insert_dataframe(df: pd.DataFrame, engine: Engine,
                     table: str = TABLE_NAME) -> None:
    """
    Bulk-insert a DataFrame into the given table.
    Assumes the table already exists (created by apply_schema).
    """
    logger.info("Inserting %d rows into %s", len(df), table)
    df.to_sql(
        name=table,
        con=engine,
        if_exists="append",   # the table exists (empty), just add rows
        index=False,          # don't materialize the pandas index
        # SQLite caps host parameters per statement at 32,766. With
        # method="multi", pandas puts chunksize * ncols placeholders in
        # one INSERT. Keep chunksize * ncols under the cap.
        chunksize=1_000,      # 1000 * 9 cols = 9000 placeholders, safely under the limit
        method="multi",       # one INSERT with many VALUES tuples (much faster than 1 row at a time)
    )
    logger.info("Insert complete")


def verify_load(engine: Engine, table: str = TABLE_NAME) -> None:
    """
    Sanity-check the load: count rows and print the first 3 as a preview.
    """
    with engine.connect() as conn:
        total = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
        customers = conn.execute(
            text(f"SELECT COUNT(DISTINCT customer_id) FROM {table}")
        ).scalar_one()

    logger.info("Verification: %d rows across %d unique customers", total, customers)


def load(df: pd.DataFrame, db_path: Path = DB_PATH) -> None:
    """
    Public entry point for the L step.

    Creates the DB (if needed), applies the schema, inserts the DataFrame,
    and verifies the result. Fully idempotent — safe to run repeatedly.
    """
    engine = build_engine(db_path)
    apply_schema(engine)
    insert_dataframe(df, engine)
    verify_load(engine)
