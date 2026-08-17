"""
Extract step of the ETL pipeline.

Reads the raw UCI Online Retail II workbook (both sheets) and returns
a single pandas DataFrame with the original columns unchanged.

No cleaning happens here. That's transform.py's job.
"""

import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

# Path constants — resolved relative to the project root so this works
# regardless of the current working directory when the pipeline runs.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_XLSX_PATH = PROJECT_ROOT / "data" / "raw" / "online_retail_II.xlsx"


def load_raw_excel(path: Path = RAW_XLSX_PATH) -> pd.DataFrame:
    """
    Read all sheets from the raw Excel workbook and stack them into
    one DataFrame.

    Parameters
    ----------
    path : Path
        Location of the .xlsx file. Defaults to data/raw/online_retail_II.xlsx.

    Returns
    -------
    pd.DataFrame
        The combined raw data, with the original columns intact:
        Invoice, StockCode, Description, Quantity, InvoiceDate,
        Price, Customer ID, Country.
    """
    if not path.exists():
        raise FileNotFoundError(
            f"Raw data file not found at {path}. "
            "Run `python src/download_data.py` first."
        )

    logger.info("Reading Excel workbook: %s", path)
    sheets = pd.read_excel(path, sheet_name=None)

    logger.info("Found %d sheets:", len(sheets))
    for name, df in sheets.items():
        logger.info("  %r -> %d rows", name, len(df))

    combined = pd.concat(sheets.values(), ignore_index=True)
    logger.info("Combined shape: %d rows x %d columns", *combined.shape)

    if len(combined) == 0:
        raise ValueError("Extract produced 0 rows. Source file may be corrupt.")

    return combined
