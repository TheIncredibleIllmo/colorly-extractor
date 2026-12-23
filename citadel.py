"""Turns a list of Citadel paints into catalog rows.

Games Workshop's chart is one picture with no text, so there is nothing to read from it. Instead a person compiles
`paints.csv`, one line per paint and pot size, and this module decides what each line means: its colour, its finish and
its usual pot size. The file is input data like the other brands' PDFs, so it is not committed.
"""

import csv
from pathlib import Path

from catalog_csv import CSV_COLUMNS_WITH_BARCODE, write_csv
from inputs import has_valid_check_digit

BRAND = "Citadel"
PAINTS_FILE = "paints.csv"

# Range -> pot size in ml when the line gives none. None: a discontinued range whose size no source states.
RANGES = {
    "Base": 12, "Layer": 12, "Shade": 18, "Dry": 12, "Contrast": 18, "Technical": None, "Air": 24, "Spray": 400,
    "Glaze": None, "Texture": None,
}
KINDS = {"", "metal", "gloss", "medium", "texture"}
FINISH_BY_RANGE = {"Shade": "Satin", "Contrast": "Satin", "Glaze": "Satin"}
FINISH_BY_NAME = {"Ardcoat": "Gloss", "Stormshield": "Matte", "Munitorum Varnish": "Matte"}
# Shades, gem paints and metals are published as a fade, often to white. The single colour of the older list is truer to
# the paint; a shade without one is the first end of its fade, because the other is only the white under it.
FADES_TO_WHITE = {"Shade"}


def rgb(hex_value: str) -> tuple[int, ...]:
    digits = hex_value.removeprefix("#")
    if len(digits) != 6:
        raise ValueError(f"Not a colour: {hex_value!r}")
    return tuple(bytes.fromhex(digits))


def color_for(line: dict) -> str:
    dark, light, listed = line["hex"], line["hexLight"], line["listHex"]
    if line["kind"] == "medium":
        return ""  # a varnish or medium: the published grey only stands for "clear"
    fades = line["range"] in FADES_TO_WHITE or line["kind"] in ("gloss", "metal")
    if listed and (not dark or (light and fades)):
        color = rgb(listed)
    elif not dark:
        return ""
    elif not light or line["range"] in FADES_TO_WHITE:
        color = rgb(dark)
    else:  # a metal, a Contrast paint or a texture: halfway between its shadow and its light
        color = tuple(round((a + b) / 2) for a, b in zip(rgb(dark), rgb(light)))
    return "#{:02X}{:02X}{:02X}".format(*color)


def finish_for(line: dict) -> str:
    if line["kind"] == "medium":
        return FINISH_BY_NAME.get(line["name"], "")
    if line["kind"] in ("metal", "gloss"):
        return "Gloss"
    return FINISH_BY_RANGE.get(line["range"], "Matte")


def make_row(line: dict) -> dict:
    if line["range"] not in RANGES or line["kind"] not in KINDS or not line["name"]:
        raise ValueError(f"Unreadable line in {PAINTS_FILE}: {line}")
    if line["barcode"] and not has_valid_check_digit(line["barcode"]):
        raise ValueError(f"Not a valid barcode in {PAINTS_FILE} for {line['name']}: {line['barcode']}")
    return {
        "brand": BRAND, "range": line["range"], "brand_code": line["brandCode"], "name_en": line["name"], "name_es": "",
        "hex": color_for(line), "finish": finish_for(line),
        "volume_ml": line["volumeMl"] or str(RANGES[line["range"]] or ""), "barcode": line["barcode"],
    }


def check(rows: list[dict]) -> None:
    """The import takes a repeated code as the same paint, so a mistyped one would silently replace another paint."""
    paints: dict[str, tuple[str, str]] = {}
    seen: set[tuple] = set()
    barcodes: set[str] = set()
    for row in rows:
        paint, code = (row["range"], row["name_en"]), row["brand_code"]
        if code and paints.setdefault(code, paint) != paint:
            raise ValueError(f"{code} is both {paints[code][1]} and {row['name_en']}")
        if (*paint, row["volume_ml"]) in seen:
            raise ValueError(f"{row['name_en']} ({row['range']}) is listed twice")
        if row["barcode"] and row["barcode"] in barcodes:
            raise ValueError(f"{row['barcode']} is on two lines")
        seen.add((*paint, row["volume_ml"]))
        barcodes.add(row["barcode"])


def run(input_dir: Path, output_dir: Path) -> list[dict]:
    path = input_dir / PAINTS_FILE
    if not path.exists():
        raise FileNotFoundError(f"Citadel's paints are read from {PAINTS_FILE}, which is not in {input_dir}")
    with open(path, newline="", encoding="utf-8-sig") as handle:
        rows = [make_row({key: value.strip() for key, value in line.items()}) for line in csv.DictReader(handle)]
    check(rows)
    order = list(RANGES)
    # Paints with no code (discontinued ones, mostly) go last in their range.
    rows.sort(key=lambda r: (order.index(r["range"]), not r["brand_code"], r["brand_code"], r["name_en"], int(r["volume_ml"] or 0)))
    write_csv("citadel_all.csv", rows, output_dir, "ALL CITADEL", CSV_COLUMNS_WITH_BARCODE)
    return rows
