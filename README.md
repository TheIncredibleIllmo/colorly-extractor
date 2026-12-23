# colorly-extractor

Reads Vallejo's PDF colour charts and writes the CSV files the Colorly catalog import takes (Admin, `POST` a CSV; see [database-seeding](../colorly-api/docs/workflows/database-seeding.md)).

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
COLORLY_EXTRACTOR_INPUT_DIR=/path/to/vallejo-charts
COLORLY_EXTRACTOR_OUTPUT_DIR=/path/to/csv
```

The same two names work as ordinary environment variables, and `--input` / `--output` override for a single run. Order: command line, then environment variable, then `.env`, then the repo folders.

## Output columns

`brand, category, brandCode, name, nameEs, hex, finish, volumeMl`, UTF-8 with a BOM.

| Column | From the chart |
|---|---|
| `brand` | always `Vallejo` |
| `category` | the range (Model Color, Liquid Metal, Game Air, Surface Primer, …) |
| `brandCode` | Vallejo's reference, e.g. `70.951` |
| `name` | English name |
| `nameEs` | Spanish name, blank when no chart gives it |
| `hex` | the swatch, `#RRGGBB`; blank for clear products (varnishes, mediums), which the import stores with no colour |
| `finish` | `Matte`, `Satin` or `Gloss`: see below |
| `volumeMl` | the bottle size in ml when the charts state it, otherwise blank: see below |

### Finish

The charts do not give a finish colour by colour, so it is decided here (and only for Vallejo):

1. A finish in the English name wins: `Gloss Varnish` is Gloss, `Satin Varnish` is Satin, `Matt Varnish` is Matte.
2. Metallics (Model Color Metallic, Game Color Metallic, Model Air Metallic, Liquid Metal) are **Gloss**.
3. Inks, Fluo and Xpress (Xpress Color, Xpress Color Intense) are **Satin**.
4. Everything else is **Matte**.

### Volume

What the charts say in their text wins: Liquid Metal 35 ml, Plastic Putty 70.400 18 ml, the Sepia and Black washes (73.200, 73.201) 200 ml. Every other paint with a colour is **17 ml**, Vallejo's usual smallest bottle (`DEFAULT_COLOR_VOLUME_ML`), **including Model Color and Model Air**, whose charts say 18 ml: the project owner chose 17 for them. A clear product (a varnish or medium) with no size in the charts stays blank.

### Not written

- **Release year** (`releasedYear`): the charts do not state one.
- **Equivalents in other brands**: the charts list Citadel, RAL, RLM and FS references, but the catalog import has no column for equivalents. Colorly works them out itself from the paint colours (ΔE2000), so they appear as soon as another brand's paints are in the catalog.

There is **no barcode column** on purpose. For Vallejo the import works the EAN-13 out from the code and stores it as *derived*, so the formula lives in one tested place (`Colorly.Core/VallejoBarcodes.cs`) and a confirmed barcode is never confused with a computed one.

## Tests

```bash
python -m pytest
```

They pin the output headers to the columns the import accepts (`CatalogCsv.cs` in `colorly-api`). When the import's columns change, change `CSV_COLUMNS` in `extractor.py` to match.

## Pull requests

Every pull request is reviewed by Claude through GitHub Actions (`.github/workflows/claude-code-review.yml`); mention `@claude` in a comment to ask it a question. A person still merges.
