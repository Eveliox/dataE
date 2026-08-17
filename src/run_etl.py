"""
End-to-end ETL orchestrator.

Runs Extract -> Transform -> Load. Fully idempotent: rerunning
rebuilds the target table from scratch.

Usage:
    python -m src.run_etl
"""

import logging
import sys
import time

from src.extract import load_raw_excel
from src.transform import transform
from src.load import load


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    logger = logging.getLogger("run_etl")

    started = time.perf_counter()
    logger.info("=== ETL run starting ===")

    try:
        raw = load_raw_excel()
        clean = transform(raw)
        load(clean)
    except Exception:
        logger.exception("ETL failed")
        return 1

    elapsed = time.perf_counter() - started
    logger.info("=== ETL run complete in %.1fs ===", elapsed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
