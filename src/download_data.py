"""
Downloads the UCI Online Retail II dataset into data/raw/.

Source: https://archive.ics.uci.edu/dataset/502/online+retail+ii
The archive is a single .xlsx workbook with two sheets:
  - 'Year 2009-2010'
  - 'Year 2010-2011'

Run from the project root:
    python src/download_data.py
"""

import sys
import zipfile
from pathlib import Path
from urllib.request import urlopen

DATA_URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"

# __file__ is this script's location. .parent walks up folders.
# So PROJECT_ROOT resolves to the folder that contains src/.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
ZIP_PATH = RAW_DIR / "online_retail_II.zip"
XLSX_PATH = RAW_DIR / "online_retail_II.xlsx"


def download(url: str, dest: Path) -> None:
    """Stream a file from a URL to disk, printing progress."""
    print(f"Downloading {url}")
    print(f"        --> {dest}")

    with urlopen(url) as response:
        total = int(response.headers.get("Content-Length", 0))
        downloaded = 0
        chunk_size = 64 * 1024  # 64 KB per chunk

        with open(dest, "wb") as f:
            while True:
                chunk = response.read(chunk_size)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)

                # Print a progress line that overwrites itself
                if total:
                    pct = downloaded / total * 100
                    print(
                        f"\r  {downloaded / 1_000_000:.1f} / {total / 1_000_000:.1f} MB "
                        f"({pct:.0f}%)",
                        end="",
                        flush=True,
                    )
        print()  # newline after progress finishes


def extract(zip_path: Path, dest_dir: Path) -> None:
    """Extract every file from a zip archive into dest_dir."""
    print(f"Extracting {zip_path.name}")
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(dest_dir)
        for name in z.namelist():
            print(f"  extracted: {name}")


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    if XLSX_PATH.exists():
        size_mb = XLSX_PATH.stat().st_size / 1_000_000
        print(f"Already have {XLSX_PATH.name} ({size_mb:.1f} MB) — skipping download.")
        return 0

    download(DATA_URL, ZIP_PATH)
    extract(ZIP_PATH, RAW_DIR)

    # Clean up the zip; we only need the xlsx
    ZIP_PATH.unlink()

    if not XLSX_PATH.exists():
        # The zip might extract to a slightly different name — list what's there
        print("\nExpected file not found. Contents of data/raw/:")
        for p in RAW_DIR.iterdir():
            print(f"  {p.name}")
        return 1

    size_mb = XLSX_PATH.stat().st_size / 1_000_000
    print(f"\nDone. Dataset saved: {XLSX_PATH} ({size_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
