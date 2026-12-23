"""Reads AK Interactive's "3rd Generation" (3Gen) tables into catalog rows.

Two AK documents, both ruled tables that start with Ref. | Type | Name | Color:
- the "3rd Generation Acrylics" dossier (2021): the general range, AFV and Figures;
- the "Equivalencias 2021" table, the only one that lists the 120 Air colours. Only its Air rows are used.

The tables have no bottle sizes, and leave out the primers, varnishes and cleaners the dossier only shows in photos,
as well as what AK released later: those are listed here (NOT_IN_THE_TABLES), from AK's own shop.
"""

import re
from pathlib import Path

import numpy as np
import pdfplumber
import pypdfium2 as pdfium

from catalog_csv import CSV_COLUMNS_WITH_BARCODE, write_csv
from inputs import BARCODES_FILE, SPANISH_NAMES_FILE, fill, read_barcodes, read_column

BRAND = "AK"
CODE_RE = re.compile(r"AK11\d{3}")
TABLE_HEADER = ["Ref.", "Type", "Name", "Color"]

# In the general table the type is only the colour of its cell, the same as the circle on the bottle's label.
CATEGORY_BY_TYPE_COLOR = {
    (0xFF, 0xED, 0x00): "Intense",
    (0xEB, 0x60, 0x25): "Standard",
    (0xE9, 0x5B, 0x0C): "Standard",
    (0x8E, 0xB5, 0xD6): "Pastel",
    (0x1C, 0x3F, 0x8B): "Metallic",
    (0x52, 0x43, 0x39): "Ink",
    (0xB2, 0xB1, 0xAF): "Auxiliary Products",
}
TYPE_COLOR_TOLERANCE = 40  # total difference over red, green and blue; the nearest two types are 100 or more apart
CATEGORY_BY_TYPE_TEXT = {"AFV": "AFV Series", "FIG": "Figure Series", "AIR": "Air Series"}
AIR = "Air Series"
CATEGORIES = [
    "Standard", "Intense", "Pastel", "Metallic", "Ink", "Color Punch", "AFV Series", "Figure Series", AIR,
    "Primers", "Effects", "Auxiliary Products",
]

# The dossier: "It comes in a 17ml bottle with dropper". AK's shop now says 18 for the same bottle; the dossier wins.
BOTTLE_ML = 17

# The mediums have a grey placeholder in the table, not a colour.
NO_COLOR_CATEGORIES = {"Auxiliary Products", "Effects"}

NAME_FIXES = {"IJA #29 Ki Midori iro (Yel-low-Green)": "IJA #29 Ki Midori iro (Yellow-Green)"}  # split by a line break

# Category, code, name, ml, finish, colour. Names, codes and sizes are the ones in AK's shop. The colours are read off
# its pictures: Color Punch from the flat background, primers from the bottle, so a primer's is only close.
NOT_IN_THE_TABLES = [
    ("Color Punch", "AK11270", "Black Purple", BOTTLE_ML, "Matte", "#21152D"),
    ("Color Punch", "AK11271", "King Purple", BOTTLE_ML, "Matte", "#1E1F3E"),
    ("Color Punch", "AK11272", "Dragon Blood", BOTTLE_ML, "Matte", "#3B1637"),
    ("Color Punch", "AK11273", "Cold Green", BOTTLE_ML, "Matte", "#01322F"),
    ("Color Punch", "AK11274", "Greenskin Punch", BOTTLE_ML, "Matte", "#003F24"),
    ("Color Punch", "AK11275", "Slime Green", BOTTLE_ML, "Matte", "#69A134"),
    ("Color Punch", "AK11276", "Afro Shadow", BOTTLE_ML, "Matte", "#26151B"),
    ("Color Punch", "AK11277", "Russet Shadow", BOTTLE_ML, "Matte", "#361B10"),
    ("Color Punch", "AK11278", "Beast Brown", BOTTLE_ML, "Matte", "#6C2D1C"),
    ("Color Punch", "AK11279", "Sun Red", BOTTLE_ML, "Matte", "#D14E3C"),
    ("Primers", "AK11240", "White Primer", 100, "Matte", "#FFFFFF"),
    ("Primers", "AK11241", "Grey Primer", 100, "Matte", "#9D9EA1"),
    ("Primers", "AK11242", "Black Primer", 100, "Matte", "#1C1C1C"),
    ("Primers", "AK11245", "Dunkelgelb RAL 7028 Dark Yellow Primer", 100, "Matte", "#EABE5B"),
    ("Primers", "AK11246", "Russian Green Primer", 100, "Matte", "#4C6C3B"),
    ("Primers", "AK11247", "Minium Red Primer", 100, "Matte", "#F44D4C"),
    ("Primers", "AK11248", "Desert Sand Primer", 100, "Matte", "#FFEAB6"),
    ("Primers", "AK11249", "Olive Drab Primer", 100, "Matte", "#6B5A41"),
    ("Primers", "AK11250", "Rust Primer", 100, "Matte", "#994133"),
    ("Primers", "AK11251", "Tracks Primer", 100, "Matte", "#6C4A3A"),
    ("Effects", "AK11260", "Blood Effect", BOTTLE_ML, "", ""),
    ("Effects", "AK11261", "Viscera Effect", BOTTLE_ML, "", ""),
    ("Effects", "AK11262", "Chipping Effect", BOTTLE_ML, "", ""),
    ("Effects", "AK11263", "Frost Effect", BOTTLE_ML, "", ""),
    ("Auxiliary Products", "AK11237", "Varnish Matt", 100, "Matte", ""),
    ("Auxiliary Products", "AK11238", "Varnish Satin", 100, "Satin", ""),
    ("Auxiliary Products", "AK11239", "Varnish Gloss", 100, "Gloss", ""),
    ("Auxiliary Products", "AK11252", "Ultra Matt Varnish", 100, "Matte", ""),
    ("Auxiliary Products", "AK11500", "Acrylic Thinner", 100, "", ""),
    ("Auxiliary Products", "AK11505", "Perfect Cleaner", 250, "", ""),
    ("Auxiliary Products", "AK11510", "Airbrush Flow Improver", 100, "", ""),
]

RENDER_SCALE = 2.0


def category_for(type_text: str, type_color: tuple[int, int, int]) -> str:
    if type_text:
        if type_text not in CATEGORY_BY_TYPE_TEXT:
            raise ValueError(f"Unknown AK type: {type_text!r}")
        return CATEGORY_BY_TYPE_TEXT[type_text]

    def distance(reference):
        return sum(abs(int(a) - b) for a, b in zip(type_color, reference))

    nearest = min(CATEGORY_BY_TYPE_COLOR, key=distance)
    if distance(nearest) > TYPE_COLOR_TOLERANCE:
        raise ValueError(f"Unknown AK type colour: {type_color}")
    return CATEGORY_BY_TYPE_COLOR[nearest]


def finish_for(category: str, name: str) -> str:
    """The dossier says the paints dry to a "perfect matte". Metallics and inks as for Vallejo: Gloss and Satin."""
    if category == "Auxiliary Products":
        return next((finish for word, finish in (("Matte", "Matte"), ("Gloss", "Gloss")) if word in name), "")
    return {"Metallic": "Gloss", "Ink": "Satin"}.get(category, "Matte")


def clean_name(text: str) -> str:
    """One line. A line that ends in a hyphen continues with no space: "(Blue-\\nGreen)" -> "(Blue-Green)"."""
    text = re.sub(r"-\n", "-", text).replace("\u2019", "'")
    text = re.sub(r"\s+", " ", text).strip()
    return NAME_FIXES.get(text, text)


def sample(pixels: np.ndarray, cell: tuple[float, float, float, float]) -> tuple[int, int, int]:
    """The middle of a cell on the rendered page, clear of its borders. The PDFs are CMYK with no colour profile."""
    x0, top, x1, bottom = cell
    width, height = x1 - x0, bottom - top
    box = pixels[
        int((top + height * 0.3) * RENDER_SCALE) : int((bottom - height * 0.3) * RENDER_SCALE),
        int((x0 + width * 0.3) * RENDER_SCALE) : int((x1 - width * 0.3) * RENDER_SCALE),
    ]
    return tuple(int(v) for v in np.median(box.reshape(-1, 3), axis=0))


def make_row(category: str, code: str, name: str, volume: int, finish: str, hex_value: str) -> dict:
    return {
        "brand": BRAND, "range": category, "brand_code": code, "name_en": name, "name_es": "",
        "hex": hex_value, "finish": finish, "volume_ml": str(volume), "barcode": "",
    }


def extract_tables(pdf_path: Path) -> list[dict]:
    rows = []
    document = pdfium.PdfDocument(str(pdf_path))
    with pdfplumber.open(str(pdf_path)) as pdf:
        for index, page in enumerate(pdf.pages):
            listed = len(CODE_RE.findall(page.extract_text() or ""))
            tables = [(t, t.extract()) for t in page.find_tables()] if listed else []
            tables = [(t, cells) for t, cells in tables if cells[0][:4] == TABLE_HEADER]
            if not tables:
                continue
            pixels = np.asarray(document[index].render(scale=RENDER_SCALE).to_pil().convert("RGB"))
            read = 0
            for table, cells in tables:
                for table_row, texts in zip(table.rows[1:], cells[1:]):
                    code, type_text, name = (texts[0] or "").strip(), (texts[1] or "").strip(), clean_name(texts[2] or "")
                    if not CODE_RE.fullmatch(code) or not name:
                        raise ValueError(f"Unreadable row on page {index + 1} of {pdf_path.name}: {texts[:3]}")
                    # The type cell is sampled only when it has no text, which would be sampled with it.
                    category = category_for(type_text, (0, 0, 0) if type_text else sample(pixels, table_row.cells[1]))
                    hex_value = ""
                    if category not in NO_COLOR_CATEGORIES:
                        hex_value = "#{:02X}{:02X}{:02X}".format(*sample(pixels, table_row.cells[3]))
                    rows.append(make_row(category, code, name, BOTTLE_ML, finish_for(category, name), hex_value))
                    read += 1
            if read != listed:
                raise ValueError(f"Page {index + 1} of {pdf_path.name} lists {listed} codes but {read} were read")
    document.close()
    return rows


def merge(tables: list[list[dict]]) -> list[dict]:
    """The Air rows come from the document that has them; everything else from the one that does not (the dossier)."""
    air_only = [[row for row in rows if row["range"] == AIR] for rows in tables]
    air = [rows for rows in air_only if rows]
    general = [rows for rows, its_air in zip(tables, air_only) if not its_air]
    if len(general) != 1 or len(air) != 1:
        raise FileNotFoundError(
            "Expected AK's 3rd Generation dossier and its Equivalencias 2021 table (the one with the Air colours), "
            f"found {len(general)} and {len(air)}"
        )
    return general[0] + air[0]


def add_products_not_in_the_tables(rows: list[dict]) -> list[dict]:
    codes = {row["brand_code"] for row in rows}
    return rows + [make_row(*product) for product in NOT_IN_THE_TABLES if product[1] not in codes]


def run(input_dir: Path, output_dir: Path) -> list[dict]:
    tables = []
    for path in sorted(input_dir.glob("*.pdf")):
        rows = extract_tables(path)
        print(f"[PARSE] {path.name} -> {len(rows)} AK rows" if rows else f"[SKIP] No AK paint table: {path.name}")
        if rows:
            tables.append(rows)

    rows = add_products_not_in_the_tables(merge(tables))
    codes = [row["brand_code"] for row in rows]
    if len(set(codes)) != len(codes):
        raise ValueError("The tables have a code twice")
    rows.sort(key=lambda row: (CATEGORIES.index(row["range"]), row["brand_code"]))

    fill(rows, "barcode", read_barcodes(input_dir / BARCODES_FILE), BARCODES_FILE)
    fill(rows, "name_es", read_column(input_dir / SPANISH_NAMES_FILE, "nameEs"), SPANISH_NAMES_FILE)

    write_csv("ak_all.csv", rows, output_dir, "ALL AK", CSV_COLUMNS_WITH_BARCODE)
    return rows
