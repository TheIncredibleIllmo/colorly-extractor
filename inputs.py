"""Optional files a person puts next to a brand's PDFs: barcodes and Spanish names. Neither is committed."""

import csv
import re
from pathlib import Path

BARCODES_FILE = "barcodes.csv"
SPANISH_NAMES_FILE = "names_es.csv"


def has_valid_check_digit(barcode: str) -> bool:
    if not re.fullmatch(r"\d{12,13}", barcode):
        return False
    digits = [int(d) for d in barcode.zfill(13)]
    return (10 - sum(d * (3 if i % 2 else 1) for i, d in enumerate(digits[:12])) % 10) % 10 == digits[12]


def read_column(path: Path, column: str) -> dict[str, str]:
    """`brandCode,<column>`. No file means nothing to add."""
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return {row["brandCode"].strip(): row[column].strip() for row in csv.DictReader(handle)}


def read_barcodes(path: Path) -> dict[str, str]:
    """`brandCode,barcode` read off bottles or product pages. Optional: a paint not listed gets a blank barcode."""
    barcodes = read_column(path, "barcode")
    wrong = [code for code, barcode in barcodes.items() if not has_valid_check_digit(barcode)]
    if wrong:
        raise ValueError(f"Not a valid barcode in {path.name} for: {', '.join(wrong)}")
    return barcodes


def fill(rows: list[dict], field: str, values: dict[str, str], filename: str) -> None:
    """Puts each value in the row with its code. A code that is not in the catalog is a mistake in the file."""
    unknown = sorted(set(values) - {row["brand_code"] for row in rows})
    if unknown:
        raise ValueError(f"{filename} has codes that are not in the catalog: {', '.join(unknown)}")
    for row in rows:
        row[field] = values.get(row["brand_code"], row[field])
