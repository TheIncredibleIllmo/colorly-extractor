# colorly-extractor

Python script that turns Vallejo's, Monument's, AK's, Green Stuff World's and AMMO's PDF colour charts, and a compiled list of Citadel's paints, into the CSV files the Colorly catalog import takes. Design docs live in the sibling repo: [colorly-api/docs](../colorly-api/docs/README.md), especially `workflows/database-seeding.md`.

**Current state:** `extractor.py` (the command, and Vallejo's reader), `monument.py`, `ak.py`, `gsw.py`, `citadel.py` and `ammo.py` (one reader per brand), `catalog_csv.py` (the CSV columns they all write), `inputs.py` (the optional barcode and Spanish-name files). The PDFs and the CSVs are not committed.

## Commands

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
python extractor.py                     # pdfs/vallejo/*.pdf -> output/*.csv
python extractor.py --brand monument    # pdfs/monument/*.pdf -> output/monument_all.csv
python extractor.py --brand ak          # pdfs/ak/*.pdf -> output/ak_all.csv
python extractor.py --brand gsw         # pdfs/gsw/*.pdf -> output/gsw_all.csv
python extractor.py --brand citadel     # pdfs/citadel/paints.csv -> output/citadel_all.csv
python extractor.py --input <dir> --output <dir>   # or COLORLY_EXTRACTOR_INPUT_DIR / _OUTPUT_DIR in .env
python -m pytest
```

## Rules

- Prefix names with `colorly-`.
- Work on a feature branch and open a pull request. Never commit or push to `main`.
- The CSV headers are a contract with the import (`colorly-api/Colorly.Api/Features/Admin/CatalogCsv.cs`). Change `CSV_COLUMNS` (`catalog_csv.py`) and `tests/test_csv_contract.py` together with it.
- Write no barcode for Vallejo: the import derives its EAN-13 from the code and marks it derived. The other brands' come only from `barcodes.csv` (Citadel's from `paints.csv`), never computed here, so a guess is never stored as a real one.
- This repo is public. No machine-specific paths, usernames or secrets in committed files: folders default to the repo, and a machine's own folders go in the gitignored `.env` (see `.env.example`) or `--input` / `--output`.
- Do not commit the brands' PDFs, `barcodes.csv`, `names_es.csv` or the generated CSVs.
