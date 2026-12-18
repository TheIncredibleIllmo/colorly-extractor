# colorly-extractor

Python script that turns Vallejo's PDF colour charts into the CSV files the Colorly catalog import takes. Design docs live in the sibling repo: [colorly-api/docs](../colorly-api/docs/README.md), especially `workflows/database-seeding.md`.

**Current state:** one script, `extractor.py`. The PDFs and the CSVs are not committed.

## Commands

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
python extractor.py                     # pdfs/vallejo/*.pdf -> output/*.csv
python extractor.py --input <dir> --output <dir>
python -m pytest
```

## Rules

- Prefix names with `colorly-`.
- Work on a feature branch and open a pull request. Never commit or push to `main`.
- The CSV headers are a contract with the import (`colorly-api/Colorly.Api/Features/Admin/CatalogCsv.cs`). Change `CSV_COLUMNS` and `tests/test_csv_contract.py` together with it.
- Write no barcode: the import derives Vallejo's EAN-13 from the code and marks it derived.
- No machine-specific paths. Folders are relative to the repo, with `--input` / `--output` to override.
- Do not commit Vallejo's PDFs or the generated CSVs.
