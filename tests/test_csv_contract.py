"""The CSV headers are a contract with the catalog import (Colorly.Api/Features/Admin/CatalogCsv.cs).

If the import's column names change, these tests fail until CSV_COLUMNS follows.
"""

import csv
from pathlib import Path

import extractor

# Column names the import accepts (CatalogCsv.cs). `brand` and `name` are required.
IMPORT_COLUMNS = {
    "brand", "name", "nameEs", "brandCode", "category", "hex",
    "rgbR", "rgbG", "rgbB", "barcode", "finish", "releasedYear", "volumeMl", "packageCode",
}


def test_every_header_is_a_column_the_import_accepts():
    assert set(extractor.CSV_COLUMNS.values()) <= IMPORT_COLUMNS


def test_the_required_columns_are_written():
    assert {"brand", "name"} <= set(extractor.CSV_COLUMNS.values())


def test_no_barcode_is_written():
    # The import works out Vallejo's EAN-13 and marks it derived; see docs/workflows/database-seeding.md.
    assert "barcode" not in extractor.CSV_COLUMNS.values()


def test_write_csv_uses_import_headers_and_a_bom(tmp_path: Path):
    row = {
        "brand": "Vallejo",
        "range": "Model Color",
        "brand_code": "70.951",
        "name_en": "White",
        "name_es": "Blanco",
        "hex": "#FFFFFF",
    }
    path = extractor.write_csv("t.csv", [row], tmp_path, "test")

    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    with open(path, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    assert rows == [
        {
            "brand": "Vallejo",
            "category": "Model Color",
            "brandCode": "70.951",
            "name": "White",
            "nameEs": "Blanco",
            "hex": "#FFFFFF",
        }
    ]


def test_default_folders_are_inside_the_repo():
    assert extractor.DEFAULT_DIR == extractor.REPO_DIR / "pdfs" / "vallejo"
    assert extractor.OUTPUT_DIR == extractor.REPO_DIR / "output"


def test_folders_can_be_overridden():
    args = extractor.parse_args(["--input", "/a", "--output", "/b"])
    assert args.input == Path("/a")
    assert args.output == Path("/b")
