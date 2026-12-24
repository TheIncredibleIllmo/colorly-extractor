# colorly-extractor

Reads Vallejo's, Monument's, AK's, Green Stuff World's and AMMO's PDF colour charts, and a list of Citadel's paints, and writes the CSV files the Colorly catalog import takes (Admin, `POST` a CSV; see [database-seeding](../colorly-api/docs/workflows/database-seeding.md)).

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

For **Monument**, put its "Swatch List" PDF in `pdfs/monument/` and run:

```bash
python extractor.py --brand monument
```

It writes `output/monument_all.csv`. See [Monument](#monument) below; the sections before it describe Vallejo.

For **AK** (3rd Generation), put its two PDFs in `pdfs/ak/` and run `python extractor.py --brand ak`. It writes `output/ak_all.csv`. See [AK](#ak).

For **Green Stuff World**, put its paint brochure in `pdfs/gsw/` and run `python extractor.py --brand gsw`. See [Green Stuff World](#green-stuff-world).

For **Citadel**, put `paints.csv` in `pdfs/citadel/` and run `python extractor.py --brand citadel`. See [Citadel](#citadel).

For **AMMO** (ATOM and Ionic), put its two PDFs in `pdfs/ammo/` and run `python extractor.py --brand ammo`. See [AMMO](#ammo).

### Using other folders

By default both folders are inside the repo. To use others without putting a path in the code, copy `.env.example` to `.env` (gitignored, so your paths stay on your machine) and fill in:

```bash
COLORLY_EXTRACTOR_INPUT_DIR=/path/to/vallejo-charts
COLORLY_EXTRACTOR_MONUMENT_INPUT_DIR=/path/to/monument-charts
COLORLY_EXTRACTOR_AK_INPUT_DIR=/path/to/ak-pdfs
COLORLY_EXTRACTOR_GSW_INPUT_DIR=/path/to/gsw-brochure
COLORLY_EXTRACTOR_CITADEL_INPUT_DIR=/path/to/citadel-list
COLORLY_EXTRACTOR_AMMO_INPUT_DIR=/path/to/ammo-charts
COLORLY_EXTRACTOR_OUTPUT_DIR=/path/to/csv
```

The same names work as ordinary environment variables, and `--input` / `--output` override for a single run. Order: command line, then environment variable, then `.env`, then the repo folders.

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

## Monument

`monument.py` reads one page of round swatches, 227 products, and adds 11 that Monument sells but does not put on the chart (varnishes, mediums, brush-on primers, sprays): 238 rows. Monument's other two PDFs, "Hues" and "Set List", repeat the same paints, so they are ignored if present.

| Column | How it is filled |
|---|---|
| `brandCode` | the full code printed on the bottle. The chart shortens it: `001` is `MPA-001`, `S01` is `MPA-S01`, `E001` is `MEA-001`, `P-002` is `MPAP-002`; `AMP-002` and `MWP-01` are already full |
| `category` | the heading on the chart; `Auxiliary Products` and `Spray Paints` for products not on it |
| `hex` | read from the rendered swatch, clear of its text. The PDF has no colour profile, so colours are close, not exact. A 1-Step swatch fades from light to dark: the middle is taken. Blank for basing textures, mediums and clear varnishes |
| `finish` | the big letter on the chart: S is `Satin`, G and M (metallic) are `Gloss`, none is `Matte`. Blank for textures, pigments and two mediums |
| `volumeMl` | 22, except Expert Acrylics 30, weathering pigments 37, primers, textures and mediums 120, sprays 500 |
| `nameEs` | blank: Monument gives no Spanish names |
| `barcode` | from an optional `barcodes.csv` (`brandCode,barcode`) next to the PDF, not committed; each check digit is verified. Blank when not listed. The import derives `MPA-001` to `MPA-075` itself |

An unknown code or heading stops the run, so a new chart cannot lose paints silently. The big letters are drawings, so a new chart with more of them needs `SATIN_CODES`, `GLOSS_CODES` and `METALLIC_CODES` updated.

## AK

`ak.py` reads the ruled tables of two AK Interactive documents, both needed, whatever the files are called:

| Document | Gives |
|---|---|
| "3rd Generation Acrylics" dossier, 2021 | 356 rows: the general range (`AK11001` to `AK11236`), AFV and Figures |
| "Equivalencias 2021" | the 120 Air colours (`AK11801` to `AK11920`), which the dossier announces but does not list. Its other rows repeat the dossier and are ignored |

It adds 31 products that no table lists (`NOT_IN_THE_TABLES`): primers, varnishes, thinner and cleaners, and what AK released later (Color Punch, effects, coloured primers). Sets are not paints, so they are left out. Total: 507 rows.

| Column | How it is filled |
|---|---|
| `category` | the type on the bottle's label. In the general table it is only a cell colour: yellow Intense, orange Standard, light blue Pastel, dark blue Metallic, brown Ink, grey Auxiliary Products |
| `hex` | the middle of the colour cell on the rendered page. The PDFs have no colour profile, so colours are close, not exact. Color Punch and primers come from AK's shop pictures; a primer's is only approximate. Blank for mediums (a grey placeholder in the table), varnishes, cleaners and effects |
| `finish` | the dossier says "perfect matte", so `Matte`; metallics `Gloss` and inks `Satin`, as for Vallejo; varnishes and mediums by their name, else blank |
| `volumeMl` | 17, as the dossier says (AK's shop now writes 18 for the same bottle); primers, varnishes, thinner and flow improver 100; Perfect Cleaner 250 |
| `nameEs` | from an optional `names_es.csv` (`brandCode,nameEs`) next to the PDFs, not committed |
| `barcode` | from an optional `barcodes.csv`, as for Monument. Blank when not listed: the import derives most of them itself (`AkBarcodes.cs` in `colorly-api`) |

A type, a row or a page that cannot be read completely stops the run.

## Green Stuff World

`gsw.py` reads the two-page paint brochure ("Folleto Pinturas", 2023): 288 products. Four are not paints (brush soap, brush repair gel, bond enforcing dust, stencil glue) and are left out, which gives 284 rows. Other PDFs in the folder are ignored.

| Column | How it is filled |
|---|---|
| `brandCode`, `name` | the text under each swatch. The brochure prints some codes on the wrong product and misspells some names; `CORRECTIONS` fixes them. A correction that no longer matches, or a repeated code, stops the run |
| `category` | the type printed next to the code (Acrylic Paints, Metal Paints, Colorshift, Wash Inks, Dipping Inks, ...) |
| `hex` | read from the rendered swatch, clear of the mixing-ball dot and icons. The brochure itself says its colours are approximate. Only acrylics, primers and fluors are flat: metals, chromes, candy and dipping inks and pigments give their average, washes and intensity inks their darker part, colorshifts their centre. Blank for varnishes, mediums, resins, interference filters and holographic |
| `finish` | acrylics, primers and pigments `Matte`; metals, chromes, colorshifts and resins `Gloss`; inks and fluors `Satin`; varnishes by their name, other auxiliaries blank |
| `volumeMl` | 17; primers and dipping inks 60; Spider Serum, its cleaner and Liquid Mask 10. The brochure's "17ml / 30ml" for inks does not say which are 30, so all are 17 |
| `nameEs`, `barcode` | from the optional `names_es.csv` and `barcodes.csv`, as for AK. The import derives most barcodes itself (`GreenStuffWorldBarcodes.cs` in `colorly-api`) |

What Green Stuff World released after the brochure (airbrush, dry brush, flexible and vivid metallic paints, opaque and transparent inks) is not in it, so it is not in the CSV.

## AMMO

`ammo.py` reads the ruled tables of two AMMO by Mig Jimenez documents, both needed, whatever the files are called:

| Document | Gives |
|---|---|
| ATOM guide ("Guía de uso", with the conversion chart) | 181 rows: `ATOM-20000` to `ATOM-20179`, and the thinner `ATOM-20500` |
| Ionic Smart Colors leaflet | 180 rows: `IONIC-0001` to `IONIC-0180` |

| Column | How it is filled |
|---|---|
| `category` | `ATOM` or `Ionic` |
| `name`, `nameEs` | the chart prints them in capitals; codes such as RAL, RLM or NATO stay so. The leaflet leaves out most Spanish accents, which `SPANISH_FIXES` puts back |
| `hex` | the middle of the colour cell on the rendered page, not counting the reference printed over it. Some look odd for their name (Sapphire Blue is pale, Baby Blue is teal): the bottles are the same |
| `finish` | ATOM `Matte` and Ionic `Satin` ("semi-matte"), as the documents say; metallics `Gloss`; satin whites and blacks by their name |
| `volumeMl` | 20 |
| `barcode` | from an optional `barcodes.csv`, as for Monument. The import derives them all itself (`AmmoBarcodes.cs` in `colorly-api`) |

The guide also says which ATOM paint replaces each older `A.MIG` paint. It shows no colour for those, so they are not in the CSV.

## Citadel

Games Workshop's chart is a picture with no text, so nothing can be read from it. A person compiles `paints.csv`, one line per paint and pot size, and `citadel.py` works out the rest. The file is not committed.

| Column of `paints.csv` | Meaning |
|---|---|
| `range`, `brandCode`, `name` | the range, the short code on the pot (`21-27`, blank when unknown) and the name |
| `kind` | `metal`, `gloss`, `medium` (clear), `texture` or blank |
| `hex`, `hexLight` | the published colour, or the dark and light ends when it is published as a fade |
| `listHex` | the single colour an older list gives, if any |
| `volumeMl`, `barcode` | that pot's size (blank: the range's usual one) and its barcode |

The colour is `hex` when it is flat. For a fade it is `listHex` for shades, gem paints and metals; without one, a shade is its dark end and anything else the middle. A `medium` has no colour. An unknown range or kind, a wrong check digit, a paint listed twice or a code on two paints stops the run.

The import derives no Citadel barcodes: they do not follow the code. Reissued pots get a new barcode while the code on the pot stays, so a paint can have several real ones (`21-18` is sold as `5011921187126` and as `5011921196302`). The catalog keeps them all: importing a second one adds it.

How to accept a barcode, since a shop's list can be wrong or old:

- from a pot in hand, or
- from a shop page that shows the short code and the barcode together, when the barcode is in no other product of that shop (some shops repeat one number on dozens of paints).

A matching name alone is not enough, and a wrong check digit is always refused.

## Tests

```bash
python -m pytest
```

They pin the output headers to the columns the import accepts, read from `CatalogCsv.cs` in `colorly-api` when that repo is next to this one (or where `COLORLY_CATALOG_CSV` points). GitHub Actions runs them on every pull request and once a month (`.github/workflows/tests.yml`). When the import's columns change, change `CSV_COLUMNS` in `catalog_csv.py` to match. The tests that read the real Monument, AK and Green Stuff World PDFs are skipped when they are not in `pdfs/`.

## Pull requests

Every pull request is reviewed by Claude through GitHub Actions (`.github/workflows/claude-code-review.yml`); the repo's owner can mention `@claude` in a comment to ask it a question. A person still merges.
