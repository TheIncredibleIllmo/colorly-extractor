"""Reads Monument Hobbies' "Swatch List" PDF (Pro Acryl, AMP, Expert Acrylics, ...) into catalog rows.

One page of round swatches under headings. Each has its name in the middle and a short code at the bottom; the full
code, the one printed on the bottle, adds a prefix (001 -> MPA-001). Monument's other two charts, "Hues" and
"Set List", show the same paints in another order, so they are not needed.
"""

import csv
import re
from pathlib import Path

import numpy as np
import pdfplumber
import pypdfium2 as pdfium

from catalog_csv import CSV_COLUMNS_WITH_BARCODE, write_csv

BRAND = "Monument"
BARCODES_FILE = "barcodes.csv"

# Chart heading -> bottle size in ml, from Monument's shop. The order is the order of the CSV.
VOLUME_BY_RANGE = {
    "Standard Colors": 22,
    "Metallics": 22,
    "Transparents": 22,
    "Signature Series": 22,
    "AMP Colors": 22,
    "Fluorescents": 22,
    "Washes": 22,
    "1-Step Colors": 22,
    "Expert Artist Acrylics": 30,
    "Primers": 120,
    "Basing Textures": 120,
    "Weathering Pigments": 37,
}

# Short code on the chart -> prefix of the full code.
CODE_PREFIXES = [
    (re.compile(r"(?:AMP-\d{3}|MWP-\d{2})"), lambda code: code),
    (re.compile(r"E\d{3}"), lambda code: "MEA-" + code[1:]),
    (re.compile(r"P-\d{3}"), lambda code: "MPAP-" + code[2:]),
    (re.compile(r"(?:\d{3}|[SFT]\d{2})"), lambda code: "MPA-" + code),
]

# The chart marks these with a big letter behind the name: S (satin), G (gloss), M (metallic, so gloss like Vallejo's).
# The letters are drawings, not text: a new chart with more of them needs these lists updated.
SATIN_CODES = {"MPA-S13", "MPA-S15", "MPA-S16", "MPA-S17", "MPA-S18", "MPA-S20", "MPA-S21", "MPA-S23", "MPA-S39"}
GLOSS_CODES = {"MPA-S14", "MPA-S19"}
METALLIC_CODES = {"MPA-S24", "MPA-S42", "AMP-010"}

# No colour, so never a colour match or an equivalent: textures, and the medium that turns a paint metallic.
NO_COLOR_RANGES = {"Basing Textures"}
NO_COLOR_CODES = {"MPA-033"}
NO_FINISH_RANGES = {"Basing Textures", "Weathering Pigments"}

NAME_FIXES = {"Pthalo Turquoise Light": "Phthalo Turquoise Light"}  # misspelled on the chart

# Sold in Monument's shop but not on the chart: range, code, name, size, finish, and the chart paint with its colour.
NOT_ON_THE_CHART = [
    ("Primers", "MPAP-013", "Brush-On White", 22, "Matte", "MPAP-003"),
    ("Primers", "MPAP-017", "Brush-On Black", 22, "Matte", "MPAP-002"),
    ("Spray Paints", "MPAR-P02", "Matte Black Primer Spray", 500, "Matte", "MPAP-002"),
    ("Spray Paints", "MPAR-P03", "Matte White Primer Spray", 500, "Matte", "MPAP-003"),
    ("Spray Paints", "MPAR-P05", "Matte Grey Primer Spray", 500, "Matte", "MPAP-005"),
    ("Spray Paints", "MPAR-V01", "Clear Matte Varnish Spray", 500, "Matte", None),
    ("Auxiliary Products", "MPAM-001", "Glaze & Wash Medium", 120, "Matte", None),
    ("Auxiliary Products", "MPAM-002", "Matte Varnish", 120, "Matte", None),
    ("Auxiliary Products", "MPAM-003", "Gloss Varnish", 120, "Gloss", None),
    ("Auxiliary Products", "MPAM-004", "NEWSH Acrylic Weathering Medium", 120, "", None),
    ("Auxiliary Products", "MPAM-005", "1-Step Special Sauce Medium", 120, "", None),
]

RENDER_SCALE = 2.0
SWATCH_SIZE = (80.0, 125.0)  # diameter in points
HEADING_SIZE = 40.0
CODE_SIZE = 13.0


def full_code(chart_code: str) -> str:
    """001 -> MPA-001, S01 -> MPA-S01, E001 -> MEA-001, P-002 -> MPAP-002; AMP-002 and MWP-01 are already full."""
    for pattern, build in CODE_PREFIXES:
        if pattern.fullmatch(chart_code):
            return build(chart_code)
    raise ValueError(f"Unknown Monument code on the chart: {chart_code!r}")


def finish_for(section: str, code: str) -> str:
    if section in NO_FINISH_RANGES:
        return ""
    if section == "Metallics" or code in METALLIC_CODES or code in GLOSS_CODES:
        return "Gloss"
    return "Satin" if code in SATIN_CODES else "Matte"


def has_color(section: str, code: str) -> bool:
    return section not in NO_COLOR_RANGES and code not in NO_COLOR_CODES


def clean_name(words: list[dict]) -> str:
    """The words of one swatch in reading order. Some are drawn twice, slightly apart: the copy is dropped."""
    kept: list[dict] = []
    for word in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if not any(
            word["text"] == k["text"] and abs(word["x0"] - k["x0"]) < 6 and abs(word["top"] - k["top"]) < 6
            for k in kept
        ):
            kept.append(word)

    lines: list[list[dict]] = []
    for word in kept:
        if lines and abs(word["top"] - lines[-1][0]["top"]) < 6:
            lines[-1].append(word)
        else:
            lines.append([word])
    text = " ".join(w["text"] for line in lines for w in sorted(line, key=lambda w: w["x0"]))
    text = text.replace("\u2019", "'")
    return NAME_FIXES.get(text, text)


def sample_hex(pixels: np.ndarray, circle: dict) -> str:
    """The colour just under the top edge, halfway across: clear of the name, the code and the big letter.

    A 1-Step swatch fades from light (left) to dark (right), so this is also its middle colour. The rendered page is
    read, not the colour stored in the PDF: that is CMYK with no colour profile, or a gradient.
    """
    center = (circle["x0"] + circle["x1"]) / 2
    radius = circle["width"] / 2
    y = circle["top"] + radius * 0.15
    box = pixels[
        int((y - 1.5) * RENDER_SCALE) : int((y + 1.5) * RENDER_SCALE),
        int((center - 3) * RENDER_SCALE) : int((center + 3) * RENDER_SCALE),
    ]
    return "#{:02X}{:02X}{:02X}".format(*np.median(box.reshape(-1, 3), axis=0).astype(int))


def make_row(section: str, code: str, name: str, volume: int, finish: str, hex_value: str) -> dict:
    return {
        "brand": BRAND, "range": section, "brand_code": code, "name_en": name, "name_es": "",
        "hex": hex_value, "finish": finish, "volume_ml": str(volume), "barcode": "",
    }


def extract_swatch_list(pdf_path: Path) -> list[dict]:
    document = pdfium.PdfDocument(str(pdf_path))
    pixels = np.asarray(document[0].render(scale=RENDER_SCALE).to_pil().convert("RGB"))
    document.close()

    rows = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        page = pdf.pages[0]
        # The text is drawn several times on top of itself (fill and outline).
        words = page.dedupe_chars(tolerance=1.5).extract_words(extra_attrs=["size"], x_tolerance=2.5)
        low, high = SWATCH_SIZE
        circles = [c for c in page.curves if c["fill"] and low < c["width"] < high and low < c["height"] < high]
        headings = [w for w in words if w["size"] > HEADING_SIZE]

        for word in words:
            if word["size"] >= CODE_SIZE:
                continue
            x, y = (word["x0"] + word["x1"]) / 2, word["top"]
            code = full_code(word["text"])
            circle = next((c for c in circles if c["x0"] < x < c["x1"] and c["top"] < y < c["bottom"]), None)
            if circle is None:
                raise ValueError(f"No swatch found around {code}")

            above = max(h["top"] for h in headings if h["top"] < y)
            title = sorted((h for h in headings if abs(h["top"] - above) < 8), key=lambda h: h["x0"])
            section = " ".join(h["text"] for h in title).rstrip(":")
            if section not in VOLUME_BY_RANGE:
                raise ValueError(f"Unknown Monument range on the chart: {section!r}")

            name = clean_name([
                w for w in words
                if CODE_SIZE < w["size"] < HEADING_SIZE
                and circle["x0"] < (w["x0"] + w["x1"]) / 2 < circle["x1"]
                and circle["top"] < w["top"] < y
            ])
            hex_value = sample_hex(pixels, circle) if has_color(section, code) else ""
            rows.append(make_row(section, code, name, VOLUME_BY_RANGE[section], finish_for(section, code), hex_value))

    order = list(VOLUME_BY_RANGE)
    return sorted(rows, key=lambda row: (order.index(row["range"]), row["brand_code"]))


def add_products_not_on_the_chart(rows: list[dict]) -> list[dict]:
    colors = {row["brand_code"]: row["hex"] for row in rows}
    extra = [
        make_row(section, code, name, volume, finish, colors[same_as] if same_as else "")
        for section, code, name, volume, finish, same_as in NOT_ON_THE_CHART
        if code not in colors
    ]
    return rows + extra


def has_valid_check_digit(barcode: str) -> bool:
    if not re.fullmatch(r"\d{12,13}", barcode):
        return False
    digits = [int(d) for d in barcode.zfill(13)]
    return (10 - sum(d * (3 if i % 2 else 1) for i, d in enumerate(digits[:12])) % 10) % 10 == digits[12]


def read_barcodes(path: Path) -> dict[str, str]:
    """`brandCode,barcode` read off bottles or product pages. Optional: a paint not listed gets a blank barcode."""
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8-sig") as handle:
        barcodes = {row["brandCode"].strip(): row["barcode"].strip() for row in csv.DictReader(handle)}
    wrong = [code for code, barcode in barcodes.items() if not has_valid_check_digit(barcode)]
    if wrong:
        raise ValueError(f"Not a valid barcode in {path.name} for: {', '.join(wrong)}")
    return barcodes


def is_swatch_list(pdf_path: Path) -> bool:
    with pdfplumber.open(str(pdf_path)) as pdf:
        return (pdf.metadata.get("Title") or "").strip().lower() == "swatch list"


def run(input_dir: Path, output_dir: Path) -> list[dict]:
    charts = [path for path in sorted(input_dir.glob("*.pdf")) if is_swatch_list(path)]
    if len(charts) != 1:
        raise FileNotFoundError(f"Expected one Monument 'Swatch List' PDF in {input_dir}, found {len(charts)}")

    print(f"[PARSE] {charts[0].name} -> Monument swatch list")
    rows = add_products_not_on_the_chart(extract_swatch_list(charts[0]))
    codes = [row["brand_code"] for row in rows]
    if len(set(codes)) != len(codes):
        raise ValueError("The chart has a code twice")

    barcodes = read_barcodes(input_dir / BARCODES_FILE)
    unknown = sorted(set(barcodes) - set(codes))
    if unknown:
        raise ValueError(f"{BARCODES_FILE} has codes that are not in the catalog: {', '.join(unknown)}")
    for row in rows:
        row["barcode"] = barcodes.get(row["brand_code"], "")

    write_csv("monument_all.csv", rows, output_dir, "ALL MONUMENT", CSV_COLUMNS_WITH_BARCODE)
    return rows
