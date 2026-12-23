"""The CSV headers are a contract with the catalog import (Colorly.Api/Features/Admin/CatalogCsv.cs).

If the import's column names change, these tests fail until CSV_COLUMNS follows.
"""

import csv
import os
import re
from pathlib import Path

import pytest

import catalog_csv
import extractor

# Column names the import accepts (CatalogCsv.cs). `brand` and `name` are required.
IMPORT_COLUMNS = {
    "brand", "name", "nameEs", "brandCode", "category", "hex",
    "rgbR", "rgbG", "rgbB", "barcode", "finish", "releasedYear", "volumeMl", "packageCode",
}


# The import's own file. The pipeline checks out colorly-api and points here; on a computer both repos are usually side by side.
CATALOG_CSV = Path(
    os.environ.get("COLORLY_CATALOG_CSV")
    or extractor.REPO_DIR.parent / "colorly-api" / "Colorly.Api" / "Features" / "Admin" / "CatalogCsv.cs"
)


@pytest.mark.skipif(
    not CATALOG_CSV.exists() and "COLORLY_CATALOG_CSV" not in os.environ, reason="colorly-api is not next to this repo"
)
def test_the_column_list_is_the_one_the_import_has():
    source = CATALOG_CSV.read_text(encoding="utf-8-sig")
    lists = re.findall(r"string\[\] (?:Required|Optional)Columns\s*=\s*\[(.*?)\];", source, re.DOTALL)

    assert len(lists) == 2, "CatalogCsv.cs no longer declares its columns the way this test reads them"
    assert set(re.findall(r'"(\w+)"', "".join(lists))) == IMPORT_COLUMNS


def test_every_header_is_a_column_the_import_accepts():
    assert set(extractor.CSV_COLUMNS.values()) <= IMPORT_COLUMNS
    assert set(catalog_csv.CSV_COLUMNS_WITH_BARCODE.values()) <= IMPORT_COLUMNS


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
        "finish": "Matte",
        "volume_ml": "18",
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
            "finish": "Matte",
            "volumeMl": "18",
        }
    ]


def test_default_folders_are_inside_the_repo():
    assert extractor.DEFAULT_DIR == extractor.REPO_DIR / "pdfs" / "vallejo"
    assert extractor.OUTPUT_DIR == extractor.REPO_DIR / "output"
    args = extractor.parse_args([], env={})
    assert args.input == extractor.DEFAULT_DIR
    assert args.output == extractor.OUTPUT_DIR


def test_folders_come_from_the_environment():
    env = {extractor.INPUT_ENV: "/in", extractor.OUTPUT_ENV: "/out"}
    args = extractor.parse_args([], env=env)
    assert args.input == Path("/in")
    assert args.output == Path("/out")


def test_a_blank_environment_value_falls_back_to_the_default():
    args = extractor.parse_args([], env={extractor.INPUT_ENV: ""})
    assert args.input == extractor.DEFAULT_DIR


def test_the_command_line_beats_the_environment():
    env = {extractor.INPUT_ENV: "/in", extractor.OUTPUT_ENV: "/out"}
    args = extractor.parse_args(["--input", "/a", "--output", "/b"], env=env)
    assert args.input == Path("/a")
    assert args.output == Path("/b")


def test_the_dotenv_file_is_read_and_the_real_environment_wins(tmp_path: Path, monkeypatch):
    dotenv = tmp_path / ".env"
    dotenv.write_text(f"{extractor.INPUT_ENV}=/from-file\n{extractor.OUTPUT_ENV}=/also-from-file\n")
    monkeypatch.setattr(extractor, "REPO_DIR", tmp_path)
    monkeypatch.setenv(extractor.OUTPUT_ENV, "/from-shell")
    monkeypatch.delenv(extractor.INPUT_ENV, raising=False)

    args = extractor.parse_args([])

    assert args.input == Path("/from-file")
    assert args.output == Path("/from-shell")
