"""What every brand's reader shares: the CSV columns the Colorly catalog import takes, and how the files are written."""

import csv
from pathlib import Path

# Field a reader fills -> column name the import expects (CatalogCsv.cs in colorly-api).
# An empty hex (a varnish, a medium) is a product with no colour, not an error.
CSV_COLUMNS = {
    "brand": "brand",
    "range": "category",
    "brand_code": "brandCode",
    "name_en": "name",
    "name_es": "nameEs",
    "hex": "hex",
    "finish": "finish",
    "volume_ml": "volumeMl",
}

# Only for a brand whose barcodes are read from a source. Vallejo's file has no such column: see extractor.py.
CSV_COLUMNS_WITH_BARCODE = {**CSV_COLUMNS, "barcode": "barcode"}


def write_csv(
    filename: str, rows: list[dict], output_dir: Path, label: str, columns: dict[str, str] = CSV_COLUMNS
) -> Path:
    output_path = output_dir / filename
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns.values()))
        writer.writeheader()
        writer.writerows({columns[field]: row[field] for field in columns} for row in rows)
    print(f"{label:24s}: exported {len(rows):3d} rows -> {output_path}")
    return output_path
