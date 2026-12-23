"""Reads Green Stuff World's paint brochure ("Folleto Pinturas") into catalog rows.

Two tall pages of swatches. Under each one the text layer has the code and the type in small print and the name below.
The sizes are in the headings, which are listed here because one heading can give two sizes ("17ml / 10ml").
"""

import re
from pathlib import Path

import numpy as np
import pdfplumber
import pypdfium2 as pdfium

from catalog_csv import CSV_COLUMNS_WITH_BARCODE, write_csv
from inputs import BARCODES_FILE, SPANISH_NAMES_FILE, fill, read_barcodes, read_column

BRAND = "Green Stuff World"
CODE_RE = re.compile(r"\d{3,5}")
SMALL_PRINT = 4.7  # font size of the code and the type
NAME_SIZES = (5, 6)
RENDER_SCALE = 4.0

# Type printed next to the code -> category, bottle size, finish, how its swatch is read.
TYPES = {
    "ACRYLIC PRIMERS": ("Acrylic Primers", 60, "Matte", "flat"),
    "ACRYLIC PAINTS": ("Acrylic Paints", 17, "Matte", "flat"),
    "FLUOR PAINT": ("Fluor Paints", 17, "Satin", "flat"),
    "CHROME PAINT": ("Chrome Paints", 17, "Gloss", "mean"),
    "METAL PAINTS": ("Metal Paints", 17, "Gloss", "mean"),
    "METAL FILTERS": ("Metal Filters", 17, "Gloss", "none"),
    "COLORSHIFT": ("Colorshift", 17, "Gloss", "centre"),
    "WASH INKS": ("Wash Inks", 17, "Satin", "dark"),
    "INTENSITY INKS": ("Intensity Inks", 17, "Satin", "dark"),
    "CANDY INKS": ("Candy Inks", 17, "Satin", "mean"),
    "DIPPING INKS": ("Dipping Inks", 60, "Satin", "mean"),
    "AUXILIARY PAINTS": ("Auxiliary Paints", 17, "", "none"),
    "UV TRANSPARENT": ("UV Resin", 17, "Gloss", "none"),
    "UV GLOW": ("UV Resin", 17, "Gloss", "none"),
    "PIGMENT RUST": ("Liquid Pigments", 17, "Matte", "mean"),
    "PIGMENT EARTH": ("Liquid Pigments", 17, "Matte", "mean"),
    "PIGMENT DUST": ("Liquid Pigments", 17, "Matte", "mean"),
}
CATEGORIES = list(dict.fromkeys(category for category, *_ in TYPES.values()))

# (printed code, printed name, 1st or 2nd time it appears) -> (code, name). The brochure repeats some codes on the next
# product and misspells some names. The right ones are in the shop and on the bottles.
CORRECTIONS = {
    ("321", "Temple Ochre", 1): ("3211", "Temple Ochre"),
    ("1887", "Olive-Brown Ops", 2): ("1858", "Yellow-Brown Ops"),
    ("2454", "Chrome", 2): ("2455", "Chrome - Airbrush"),
    ("2454", "Black Chrome", 1): ("2577", "Black Chrome - Airbrush"),
    ("1606", "Burning Gold", 2): ("1607", "Martian Green"),
    ("1656", "Spider Serum Cleaner", 1): ("1657", "Spider Serum Cleaner"),
    ("1743", "Gloss Primer Negro", 1): ("1743", "Gloss Primer Black"),
    ("1873", "Sirensclale Green", 1): ("1873", "Sirenscale Green"),
    ("2100", "Conductive paint", 1): ("2100", "Conductive Paint"),
    ("2639", "Maxx Matte", 1): ("2639", "Maxx Matt Varnish"),
    ("3514", "Orange", 1): ("3514", "Glow Orange"),
}
NOT_PAINTS = {"2327", "9329", "2985", "2535"}  # brush soap, brush repair gel, bond enforcing dust, stencil glue
TEN_ML = {"1656", "1657", "1748"}
FINISH_BY_CODE = {"1743": "Gloss", "1744": "Gloss", "1878": "Satin", "2639": "Matte", "1746": "Matte", "11947": "Matte"}
# Effects drawn as a splash of their own colour on white; every other auxiliary has only an illustration.
SPLASHES = {"1709", "1718", "1890", "4147", "4148", "2398", "2399"}
NO_COLOR = {"1673"}  # Holographic Paint: a rainbow over whatever is under it
BLACKS = {"1743", "11947"}  # Gloss Primer Black has a shine across it, Maxx Darth a white logo


def swatch_color(pixels: np.ndarray, how: str) -> str:
    """One colour for a swatch. Only `flat` ones have a single colour: the others fade, shine or have a texture."""
    flat = pixels.reshape(-1, 3).astype(float)
    light = flat @ (0.299, 0.587, 0.114)
    if how == "flat":
        color = np.median(flat, axis=0)
    elif how == "mean":
        color = flat.mean(axis=0)
    elif how == "centre":  # a colorshift paint seen from the front
        width = pixels.shape[1]
        color = pixels[:, int(width * 0.4) : int(width * 0.6)].reshape(-1, 3).mean(axis=0)
    elif how == "dark":  # an ink fades to white where it is thin: the darker part is the ink itself
        color = flat[light <= np.quantile(light, 0.4)].mean(axis=0)
    elif how == "splash":
        color = np.median(flat[light < 215], axis=0)
    elif how == "black":
        color = np.median(flat[light < 60], axis=0)
    else:
        raise ValueError(f"Unknown way to read a swatch: {how}")
    return "#{:02X}{:02X}{:02X}".format(*(int(round(v)) for v in color))


def swatch_box(code: dict, pitch: float, how: str) -> tuple[float, float, float, float]:
    """The part of the swatch above a code that is clear of its rounded edge, the mixing-ball dot and any icon."""
    left, bottom, width = code["x0"] - 1.9, code["top"] - 2.5, pitch - 7.7
    if how == "flat":
        return left + 5, bottom - 14, left + width * 0.55, bottom - 6
    right = left + width * (0.64 if how == "mean" and pitch > 50 else 0.96)
    return left + width * 0.04, bottom - 18, right, bottom - 3


def correct(products: list[dict]) -> list[dict]:
    """Applies CORRECTIONS. One that no longer matches means a new brochure, whose codes must be looked at again."""
    seen: dict[tuple[str, str], int] = {}
    used = set()
    for product in products:
        printed = (product["code"], product["name"])
        seen[printed] = seen.get(printed, 0) + 1
        key = (*printed, seen[printed])
        if key in CORRECTIONS:
            product["code"], product["name"] = CORRECTIONS[key]
            used.add(key)
    if missing := set(CORRECTIONS) - used:
        raise ValueError(f"The brochure changed; these corrections no longer apply: {sorted(missing)}")
    codes = [product["code"] for product in products]
    if repeated := sorted({code for code in codes if codes.count(code) > 1}):
        raise ValueError(f"Two products have the same code: {', '.join(repeated)}")
    return products


def make_row(product: dict) -> dict | None:
    code, name, pixels = product["code"], product["name"], product["pixels"]
    if code in NOT_PAINTS:
        return None
    category, volume, finish, how = TYPES[product["type"]]
    if code in SPLASHES:
        how = "splash"
    elif code in BLACKS:
        how = "black"
    elif code in NO_COLOR:
        how = "none"
    return {
        "brand": BRAND, "range": category, "brand_code": code, "name_en": name, "name_es": "",
        "hex": "" if how == "none" else swatch_color(pixels(how), how),
        "finish": FINISH_BY_CODE.get(code, finish),
        "volume_ml": str(10 if code in TEN_ML else volume), "barcode": "",
    }


def extract_page(page, image: np.ndarray) -> list[dict]:
    words = page.extract_words(extra_attrs=["size"], x_tolerance=1.2)
    small = [w for w in words if round(w["size"], 1) == SMALL_PRINT]
    codes = [w for w in small if CODE_RE.fullmatch(w["text"])]
    # A row's baselines differ by up to a tenth of a point.
    codes.sort(key=lambda w: (round(w["top"] / 3), w["x0"]))
    products = []
    for code in codes:
        row = [other["x0"] for other in codes if abs(other["top"] - code["top"]) < 2]
        # A gap in a row, or a single swatch, says nothing about the width of a column.
        gaps = [b - a for a, b in zip(sorted(row), sorted(row)[1:])]
        pitch = min([*gaps, 52.0])
        cell = [w for w in words if code["x0"] - 2 <= w["x0"] < code["x0"] + pitch - 3 and w is not code]
        kind = " ".join(w["text"] for w in cell if w in small and abs(w["top"] - code["top"]) < 2).upper()
        name = " ".join(
            w["text"] for w in cell if NAME_SIZES[0] < w["size"] < NAME_SIZES[1] and 3 < w["top"] - code["top"] < 10
        )
        if kind not in TYPES or not name:
            raise ValueError(f"Unreadable product {code['text']} on page {page.page_number}: {kind!r}, {name!r}")

        def pixels(how, code=code, pitch=pitch):
            x0, top, x1, bottom = (int(v * RENDER_SCALE) for v in swatch_box(code, pitch, how))
            return image[top:bottom, x0:x1]

        products.append({"code": code["text"], "type": kind, "name": name, "pixels": pixels})
    return products


def extract_brochure(pdf_path: Path) -> list[dict]:
    products = []
    document = pdfium.PdfDocument(str(pdf_path))
    with pdfplumber.open(str(pdf_path)) as pdf:
        for index, page in enumerate(pdf.pages):
            image = np.asarray(document[index].render(scale=RENDER_SCALE).to_pil().convert("RGB"))
            products += extract_page(page, image)
    document.close()
    return [row for product in correct(products) if (row := make_row(product))]


def is_brochure(pdf_path: Path) -> bool:
    with pdfplumber.open(str(pdf_path)) as pdf:
        text = pdf.pages[0].extract_text() or ""
    return "ACRYLIC PRIMERS" in text and "CHROME PAINT" in text


def run(input_dir: Path, output_dir: Path) -> list[dict]:
    brochures = [path for path in sorted(input_dir.glob("*.pdf")) if is_brochure(path)]
    if len(brochures) != 1:
        raise FileNotFoundError(
            f'Expected one Green Stuff World paint brochure ("Folleto Pinturas") in {input_dir}, found {len(brochures)}'
        )
    rows = extract_brochure(brochures[0])
    rows.sort(key=lambda row: (CATEGORIES.index(row["range"]), int(row["brand_code"])))
    fill(rows, "barcode", read_barcodes(input_dir / BARCODES_FILE), BARCODES_FILE)
    fill(rows, "name_es", read_column(input_dir / SPANISH_NAMES_FILE, "nameEs"), SPANISH_NAMES_FILE)
    write_csv("gsw_all.csv", rows, output_dir, "ALL GREEN STUFF WORLD", CSV_COLUMNS_WITH_BARCODE)
    return rows
