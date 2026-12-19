# colorlyb-extractor

Python script that turns Vallejo's PDF colour charts into the CSV files the Colorlyb catalog import takes. Design docs live in the sibling repo: [colorlyb-api/docs](../colorlyb-api/docs/README.md), especially `workflows/database-seeding.md`.

**Current state:** one script, `extractor.py`. The PDFs and the CSVs are not committed.

## Commands

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
python extractor.py                     # pdfs/vallejo/*.pdf -> output/*.csv
python extractor.py --input <dir> --output <dir>   # or COLORLYB_EXTRACTOR_INPUT_DIR / _OUTPUT_DIR in .env
python -m pytest
```

## Rules

- Prefix names with `colorlyb-`.
- Work on a feature branch and open a pull request. Never commit or push to `main`.
- The CSV headers are a contract with the import (`colorlyb-api/Colorlyb.Api/Features/Admin/CatalogCsv.cs`). Change `CSV_COLUMNS` and `tests/test_csv_contract.py` together with it.
- Write no barcode: the import derives Vallejo's EAN-13 from the code and marks it derived.
- This repo is public. No machine-specific paths, usernames or secrets in committed files: folders default to the repo, and a machine's own folders go in the gitignored `.env` (see `.env.example`) or `--input` / `--output`.
- Do not commit Vallejo's PDFs or the generated CSVs.
