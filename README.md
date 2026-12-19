# colorlyb-extractor

Reads Vallejo's PDF colour charts and writes the CSV files the Colorlyb catalog import takes (Admin, `POST` a CSV; see [database-seeding](../colorlyb-api/docs/workflows/database-seeding.md)).

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

## Run

1. Put Vallejo's chart PDFs in `pdfs/vallejo/`. They are not committed.
2. Run:

   ```bash
   python extractor.py
   ```

   The CSVs are written to `output/`: one per range (`model_color.csv`, `liquid_metal.csv`, …) and a master `vallejo_all.csv`. They are not committed either.

### Using other folders

By default both folders are inside the repo. To use others without putting a path in the code, copy `.env.example` to `.env` (gitignored, so your paths stay on your machine) and fill in:

```bash
COLORLYB_EXTRACTOR_INPUT_DIR=/path/to/vallejo-charts
COLORLYB_EXTRACTOR_OUTPUT_DIR=/path/to/csv
```

The same two names work as ordinary environment variables, and `--input` / `--output` override for a single run. Order: command line, then environment variable, then `.env`, then the repo folders.

## Output columns

`brand, category, brandCode, name, nameEs, hex`, UTF-8 with a BOM.

| Column | From the chart |
|---|---|
| `brand` | always `Vallejo` |
| `category` | the range (Model Color, Liquid Metal, Game Air, Surface Primer, …) |
| `brandCode` | Vallejo's reference, e.g. `70.951` |
| `name` | English name |
| `nameEs` | Spanish name, blank when no chart gives it |
| `hex` | the swatch, `#RRGGBB`; blank for clear products (varnishes, mediums), which the import stores with no colour |

There is **no barcode column** on purpose. For Vallejo the import works the EAN-13 out from the code and stores it as *derived*, so the formula lives in one tested place (`Colorlyb.Core/VallejoBarcodes.cs`) and a confirmed barcode is never confused with a computed one.

## Tests

```bash
python -m pytest
```

They pin the output headers to the columns the import accepts (`CatalogCsv.cs` in `colorlyb-api`). When the import's columns change, change `CSV_COLUMNS` in `extractor.py` to match.
