"""Reads AMMO by Mig Jimenez's two colour charts into catalog rows.

- the ATOM guide ("Guia de uso"): ruled tables of ATOM | COLOR NAME | NOMBRE DEL COLOR | RAL/RLM/FS/BS | ... The colour is
  the background of the RAL/RLM/FS/BS cell, often with a reference printed over it;
- the Ionic Smart Colors leaflet: two ruled tables of IONIC | COLOR REFERENCE | COLOR NAME | NOMBRE DEL COLOR.

The guide also has a conversion chart from the older A.MIG paints to ATOM. It shows no colours, so it is not read.
"""

import re
from pathlib import Path

import numpy as np
import pdfplumber
import pypdfium2 as pdfium

from catalog_csv import CSV_COLUMNS_WITH_BARCODE, write_csv
from inputs import BARCODES_FILE, fill, read_barcodes

BRAND = "AMMO by Mig Jimenez"
BOTTLE_ML = 20  # both charts are of 20 ml bottles
RENDER_SCALE = 6.0
INK_MARGIN = 0.12  # share of a colour cell left out at each edge, clear of the ruling

# First header cell -> category, code, how many paints the chart has, and the column that holds the colour.
RANGES = {
    "ATOM": ("ATOM", re.compile(r"ATOM-2\d{4}"), 181, 3),
    "IONIC": ("Ionic", re.compile(r"IONIC-0\d{3}"), 180, 1),
}
CATEGORIES = [category for category, *_ in RANGES.values()]
NO_COLOR = {"ATOM-20500"}  # Thinner and Cleaner

METALLIC = re.compile(r"\b(metal|metallic|steel|silver|copper|bronze|gold|brass|aluminum|iron|aotake)\b", re.IGNORECASE)
NOT_METALLIC = {"ATOM-20020", "IONIC-0167"}  # Gold Yellow and Steel Shadow are plain colours

# Words that stay in capitals; everything else in the charts is in capitals only as a style.
KEEP_UPPER = {"RAL", "RLM", "FS", "BS", "DG", "IDF", "IJA", "IJN", "US", "USN", "UK", "RAF", "NATO", "OTAN", "II", "III", "IV", "I"}
SMALL_WORDS = {"de", "del", "la", "el", "y", "and", "of", "the"}

# The Ionic leaflet leaves out most accents and misspells one name.
SPANISH_FIXES = {
    "acido": "ácido", "calido": "cálido", "comillo": "colmillo", "dragon": "dragón", "elfica": "élfica", "frio": "frío",
    "lapida": "lápida", "magico": "mágico", "marron": "marrón", "mediterraneo": "mediterráneo",
    "melocoton": "melocotón", "mistico": "místico", "oceano": "océano", "oxido": "óxido", "purpura": "púrpura",
    "relampago": "relámpago", "salmon": "salmón", "superheroe": "superhéroe", "tentaculo": "tentáculo", "verdin": "verdín",
}
SPANISH_NAMES = {"MARINE VERDE OSCURO": "VERDE MARINO OSCURO"}


def finish_for(category: str, code: str, name: str) -> str:
    """The guide: ATOM dries to "a smooth, uniform and durable matte finish". The leaflet: Ionic is "semi-matte"."""
    if code in NO_COLOR:
        return ""
    lowered = name.lower()
    if "satin" in lowered:
        return "Satin"
    if "gloss" in lowered:
        return "Gloss"
    if METALLIC.search(name) and code not in NOT_METALLIC:
        return "Gloss"
    return "Matte" if category == "ATOM" else "Satin"


def clean_name(text: str) -> str:
    """The charts print names in capitals: "US DESERT TAN" -> "US Desert Tan", "GERMAN SAND BEIGE RAL8031" -> "... RAL 8031"."""
    text = re.sub(r"\s+", " ", text.replace("\u2019", "'").replace("\u00b4", "'")).strip()
    text = re.sub(r"\b(RAL|RLM|FS)(\d)", r"\1 \2", text)
    words = []
    for index, word in enumerate(text.split(" ")):
        bare = re.sub(r"[^\w]", "", word)
        if bare.upper() in KEEP_UPPER or word.upper() == "EE.UU." or any(c.isdigit() for c in bare):
            words.append(word.upper())
        elif index and word.lower() in SMALL_WORDS:
            words.append(word.lower())
        else:
            words.append(re.sub(r"[^\W\d_]+", lambda m: m.group().capitalize(), word))
    return " ".join(words)


def clean_spanish_name(text: str) -> str:
    text = SPANISH_NAMES.get(text, text)
    return clean_name(" ".join(SPANISH_FIXES.get(word.lower(), word) for word in text.split()))


def swatch_hex(pixels: np.ndarray) -> str:
    """The cell's own colour: each column's median, so a printed reference does not count, then the middle of the fade."""
    columns = np.median(pixels.reshape(pixels.shape[0], pixels.shape[1], 3), axis=0)
    color = np.median(columns, axis=0)
    return "#{:02X}{:02X}{:02X}".format(*(int(round(v)) for v in color))


def cell_pixels(image: np.ndarray, cell: tuple[float, float, float, float]) -> np.ndarray:
    x0, top, x1, bottom = cell
    dx, dy = (x1 - x0) * INK_MARGIN, (bottom - top) * INK_MARGIN
    return image[
        int((top + dy) * RENDER_SCALE) : int((bottom - dy) * RENDER_SCALE),
        int((x0 + dx) * RENDER_SCALE) : int((x1 - dx) * RENDER_SCALE),
    ]


def make_row(category: str, code: str, name: str, name_es: str, hex_value: str) -> dict:
    return {
        "brand": BRAND, "range": category, "brand_code": code, "name_en": clean_name(name), "name_es": clean_spanish_name(name_es),
        "hex": hex_value, "finish": finish_for(category, code, name), "volume_ml": str(BOTTLE_ML), "barcode": "",
    }


def extract_chart(pdf_path: Path) -> list[dict]:
    rows = []
    document = pdfium.PdfDocument(str(pdf_path))
    with pdfplumber.open(str(pdf_path)) as pdf:
        for index, page in enumerate(pdf.pages):
            tables = [t for t in page.find_tables() if t.rows and (t.extract()[0][0] or "").strip() in RANGES]
            if not tables:
                continue
            image = np.asarray(document[index].render(scale=RENDER_SCALE).to_pil().convert("RGB"))
            for table in tables:
                texts = table.extract()
                category, pattern, _, color_column = RANGES[texts[0][0].strip()]
                for text, line in zip(texts[1:], table.rows[1:]):
                    code, name, name_es = (text[0] or "").strip(), *((text[i] or "").strip() for i in name_columns(category))
                    if not pattern.fullmatch(code) or not name or not name_es:
                        raise ValueError(f"Unreadable line on page {index + 1} of {pdf_path.name}: {text[:4]}")
                    hex_value = "" if code in NO_COLOR else swatch_hex(cell_pixels(image, line.cells[color_column]))
                    rows.append(make_row(category, code, name, name_es, hex_value))
    document.close()
    return rows


def name_columns(category: str) -> tuple[int, int]:
    return (1, 2) if category == "ATOM" else (2, 3)


def check(rows: list[dict]) -> None:
    codes = [row["brand_code"] for row in rows]
    if repeated := sorted({code for code in codes if codes.count(code) > 1}):
        raise ValueError(f"Two paints have the same code: {', '.join(repeated)}")
    for category, _, expected, _ in RANGES.values():
        found = sum(row["range"] == category for row in rows)
        if found != expected:
            raise ValueError(f"Expected {expected} {category} paints, found {found}. Is the chart missing, or a new one?")


def run(input_dir: Path, output_dir: Path) -> list[dict]:
    rows = [row for path in sorted(input_dir.glob("*.pdf")) for row in extract_chart(path)]
    check(rows)
    rows.sort(key=lambda row: (CATEGORIES.index(row["range"]), row["brand_code"]))
    fill(rows, "barcode", read_barcodes(input_dir / BARCODES_FILE), BARCODES_FILE)
    write_csv("ammo_all.csv", rows, output_dir, "ALL AMMO", CSV_COLUMNS_WITH_BARCODE)
    return rows
