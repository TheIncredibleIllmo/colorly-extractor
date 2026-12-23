import argparse
import csv
import io
import os
import re
from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pdfplumber
import pypdf
import pypdfium2 as pdfium
from dotenv import dotenv_values
from PIL import Image, ImageCms


# Where the PDFs are read from and the CSVs written to. Nothing machine-specific is
# committed: by default both folders sit inside this repo; set COLORLY_EXTRACTOR_INPUT_DIR
# and COLORLY_EXTRACTOR_OUTPUT_DIR (in your shell or in the gitignored .env) to use others,
# or pass --input / --output. Order: command line, then environment, then .env, then default.
REPO_DIR = Path(__file__).resolve().parent
DEFAULT_DIR = REPO_DIR / "pdfs" / "vallejo"
OUTPUT_DIR = REPO_DIR / "output"
INPUT_ENV = "COLORLY_EXTRACTOR_INPUT_DIR"
OUTPUT_ENV = "COLORLY_EXTRACTOR_OUTPUT_DIR"


def load_environment() -> dict[str, str | None]:
    """The real environment over the values in .env, without changing os.environ."""
    return {**dotenv_values(REPO_DIR / ".env"), **os.environ}

CODE_RE = re.compile(r"^\d{2}\.\d{3}$")
GERMAN_LABEL_RE = re.compile(
    r"\b(RAL\d+|RLM\d+|Weiss|Rot|Grau|Grün|Blau|Braun|Gelb|Schwarz)\b",
    re.IGNORECASE,
)

CLASSES = [
    "Model Color",
    "Model Color Metallic",
    "Liquid Metal",
    "Game Color",
    "Game Color Metallic",
    "Game Color Ink",
    "Game Color Wash",
    "Game Color Fluo",
    "Game Color Special FX",
    "Xpress Color",
    "Xpress Color Intense",
    "Game Air",
    "Model Air",
    "Model Air Metallic",
    "Surface Primer",
    "Auxiliary Products",
]

SORT_BY_CODE_CLASSES = {"Surface Primer", "Auxiliary Products"}

# Prioridad de fuentes bilingües al buscar traducciones por coincidencia exacta de name_en
ES_LOOKUP_PRIORITY = {
    "Game Air": 0,
    "Surface Primer": 0,
    "Model Air": 1,
    "Model Air Metallic": 1,
    "Model Color": 2,
    "Model Color Metallic": 2,
    "Liquid Metal": 2,
    "Auxiliary Products": 2,
}

# Campo que recoge el extractor -> nombre de columna que espera la importación del catálogo de Colorly.
# No hay columna de código de barras: la importación calcula el EAN-13 de Vallejo a partir de brand_code
# (8429551 + 5 dígitos + dígito de control) y lo guarda marcado como "calculado" hasta que una botella lo confirme.
# Un hex vacío (barnices, mediums) es un producto sin color, no un error.
CSV_COLUMNS = {
    "brand": "brand",
    "range": "category",
    "brand_code": "brandCode",
    "name_en": "name",
    "name_es": "nameEs",
    "hex": "hex",
    "finish": "finish",
    "volume_ml": "volumeMl",
}

# Acabado de Vallejo. Los PDF no lo dan color por color, así que se decide así (acordado con el dueño del proyecto):
# 1) si el nombre en inglés lo dice (Gloss Varnish, Satin Varnish, Matt Varnish), eso;
# 2) metálicos: Gloss; tintas (Ink), Fluo y Xpress: Satin;
# 3) todo lo demás: Matte.
GLOSS_RANGES = {"Model Color Metallic", "Game Color Metallic", "Model Air Metallic", "Liquid Metal"}
SATIN_RANGES = {"Game Color Ink", "Game Color Fluo", "Xpress Color", "Xpress Color Intense"}
FINISH_IN_NAME = [
    (re.compile(r"\bgloss(?:y)?\b", re.IGNORECASE), "Gloss"),
    (re.compile(r"\bsatin\b", re.IGNORECASE), "Satin"),
    (re.compile(r"\bmat(?:t|te)?\b", re.IGNORECASE), "Matte"),
]

# Volúmenes (ml) que dicen los textos de los PDF: Liquid Metal, "botellas de 35 ml"; Plastic Putty 70.400,
# "botella de 18 ml"; los lavados Sepia y Negro de Game Color, "200 ml". Model Color y Model Air dicen "18 ml" en los
# PDF, pero el dueño del proyecto decidió que llevan 17 ml como el resto de los colores de Vallejo.
# Donde los PDF no dicen el tamaño, un color (una fila con hex) lleva el tamaño habitual de Vallejo, 17 ml
# (indicado por el dueño del proyecto: la botella más pequeña de todos sus colores). Un producto sin color
# (barnices, mediums, el resto de auxiliares) no lleva tamaño si los PDF no lo dicen.
DEFAULT_COLOR_VOLUME_ML = 17
VOLUME_BY_RANGE = {
    "Liquid Metal": 35,
}
VOLUME_BY_CODE = {"70.400": 18, "73.200": 200, "73.201": 200}


def finish_for(section: str, name_en: str) -> str:
    """Matte, Satin or Gloss for a Vallejo paint (see GLOSS_RANGES, SATIN_RANGES)."""
    for pattern, finish in FINISH_IN_NAME:
        if pattern.search(name_en):
            return finish
    if section in GLOSS_RANGES:
        return "Gloss"
    if section in SATIN_RANGES:
        return "Satin"
    return "Matte"


def volume_for(section: str, code: str, hex_value: str = "") -> str:
    """The bottle size in ml: what the charts state; else 17 for a paint with a colour; else "" (a clear product)."""
    volume = VOLUME_BY_CODE.get(code) or VOLUME_BY_RANGE.get(section) or (DEFAULT_COLOR_VOLUME_ML if hex_value else None)
    return str(volume) if volume else ""


def build_icc_transform(pdf_path: Path):
    """Carga el perfil ICC Coated FOGRA39 embebido en el PDF para CMYK -> sRGB exacto."""
    reader = pypdf.PdfReader(str(pdf_path))
    cmyk_profile = None
    try:
        output_intent = reader.trailer["/Root"]["/OutputIntents"][0].get_object()
        profile = output_intent.get("/DestOutputProfile")
        if profile is not None:
            icc_bytes = profile.get_object().get_data()
            cmyk_profile = ImageCms.ImageCmsProfile(io.BytesIO(icc_bytes))
    except (AttributeError, IndexError, KeyError, pypdf.errors.PdfReadError):
        cmyk_profile = None

    if cmyk_profile is None:
        cmyk_profile = ImageCms.createProfile("CMYK")

    srgb_profile = ImageCms.createProfile("sRGB")
    bpc_flag = (
        ImageCms.Flags.BLACKPOINTCOMPENSATION
        if hasattr(ImageCms, "Flags")
        else ImageCms.FLAGS["BLACKPOINTCOMPENSATION"]
    )
    return ImageCms.buildTransform(
        cmyk_profile,
        srgb_profile,
        "CMYK",
        "RGB",
        renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
        flags=bpc_flag,
    )


def cmyk_to_hex(transform, cmyk: tuple) -> str:
    values = tuple(int(round(np.clip(float(v), 0.0, 1.0) * 255)) for v in cmyk)
    rgb = ImageCms.applyTransform(
        Image.new("CMYK", (1, 1), values), transform
    ).getpixel((0, 0))
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def render_page(pdf_path: Path, page_index: int, scale: float = 2.0) -> Image.Image:
    doc = pdfium.PdfDocument(str(pdf_path))
    pil_img = doc[page_index].render(scale=scale).to_pil()
    doc.close()
    return pil_img


def sample_rendered_hex(
    pil_img: Image.Image,
    scale: float,
    x0: float,
    top: float,
    width: float,
    height: float,
    metallic_gradient: bool = False,
) -> str:
    """Muestrea la mediana sRGB sobre la página renderizada.
    En degradados metálicos (franja blanca central de brillo), muestrea la
    tira izquierda de pigmento real (8%-22% del ancho).
    """
    if metallic_gradient:
        xf0, xf1 = 0.08, 0.22
        yf0, yf1 = 0.20, 0.80
    else:
        xf0, xf1 = 0.25, 0.75
        yf0, yf1 = 0.25, 0.75

    box = (
        max(0, int((x0 + width * xf0) * scale)),
        max(0, int((top + height * yf0) * scale)),
        min(pil_img.width, int((x0 + width * xf1) * scale)),
        min(pil_img.height, int((top + height * yf1) * scale)),
    )
    pixels = np.asarray(pil_img.crop(box)).reshape(-1, 3)
    median = np.median(pixels, axis=0).astype(int)
    return "#{:02X}{:02X}{:02X}".format(*median)


def clean_name(text: str) -> str:
    text = re.sub(r"\bCamoufl\s+age\b", "Camouflage", text)
    text = re.sub(r"\bCamufl\s+aje\b", "Camuflaje", text)
    return re.sub(r"\s+", " ", text).strip()


def extract_names_below_code(
    page,
    code_x0: float,
    code_top: float,
    pitch: float,
    bilingual: bool,
) -> tuple[str, str]:
    """Extrae (name_en, name_es) justo debajo de un código de pintura,
    filtrando estrictamente por tamaño (5.2..6.4 pt) para excluir badges de
    posición (5.0 pt) y títulos de sección (7.0+ pt).
    """
    crop = page.crop(
        (
            max(0.0, code_x0 - 0.8),
            min(page.height, code_top + 5.8),
            min(page.width, code_x0 + pitch - 0.5),
            min(page.height, code_top + 19.5),
        )
    )
    chars = [ch for ch in crop.chars if 5.2 <= ch["size"] < 6.4]

    lines: dict[float, list] = {}
    for ch in chars:
        matched = next((k for k in lines if abs(k - ch["top"]) < 1.8), None)
        key = matched if matched is not None else round(ch["top"], 2)
        lines.setdefault(key, []).append(ch)

    ordered = [
        clean_name("".join(c["text"] for c in sorted(lines[k], key=lambda c: c["x0"])))
        for k in sorted(lines)
    ]
    ordered = [ln for ln in ordered if ln]
    if not ordered:
        return "", ""
    if not bilingual:
        return " ".join(ordered), ""
    return ordered[0], (ordered[1] if len(ordered) > 1 else "")


def resolve_swatch_hex(
    page,
    pil_img: Image.Image,
    scale: float,
    transform,
    code_x0: float,
    code_top: float,
    swatch_w: float,
    swatch_h: float,
    gap_above: float,
    metallic_gradient: bool = False,
) -> tuple[str, str]:
    """Devuelve (hex_value, source_type) para la muestra situada encima del código."""
    candidates = [
        r
        for r in page.rects
        if abs(r["x0"] - code_x0) < 3.0
        and (code_top - 8.0) < r["bottom"] < (code_top + 1.5)
        and r["width"] > 20.0
        and r["height"] > 10.0
    ]
    filled = [r for r in candidates if r.get("fill") is True]
    unfilled = [
        r for r in candidates if r.get("fill") is False and r.get("stroke") is True
    ]

    if filled:
        rect = filled[0]
        color = rect.get("non_stroking_color")
        if isinstance(color, (tuple, list)) and len(color) == 4:
            return cmyk_to_hex(transform, color), "vector_cmyk"
        # Spot color (Separation / DeviceN con tint escalar como 1.0)
        return (
            sample_rendered_hex(
                pil_img, scale, rect["x0"], rect["top"], rect["width"], rect["height"]
            ),
            "spot_rendered",
        )

    if unfilled:
        # Producto auxiliar / transparente sin relleno (barnices, mediums, etc.)
        return "", "unfilled_auxiliary"

    est_top = code_top - gap_above - swatch_h
    return (
        sample_rendered_hex(
            pil_img,
            scale,
            code_x0,
            est_top,
            swatch_w,
            swatch_h,
            metallic_gradient=metallic_gradient,
        ),
        "raster_rendered",
    )


def find_panel_codes(page, x0: float, x1: float) -> list[dict]:
    crop = page.crop((x0, 0, x1, page.height))
    words = crop.extract_words(extra_attrs=["fontname", "size"])
    codes = [w for w in words if CODE_RE.fullmatch(w["text"]) and w["size"] >= 6.5]
    codes.sort(key=lambda w: (round(w["top"] / 5.0), w["x0"]))
    return codes


def make_row(
    section: str, code: str, name_en: str, name_es: str, hex_value: str
) -> dict:
    return {
        "brand": "Vallejo",
        "range": section,
        "brand_code": code,
        "name_en": name_en,
        "name_es": name_es,
        "hex": hex_value,
        "finish": finish_for(section, name_en),
        "volume_ml": volume_for(section, code, hex_value),
    }


def extract_model_color(pdf_path: Path) -> dict[str, list[dict]]:
    buckets = {name: [] for name in CLASSES}
    transform = build_icc_transform(pdf_path)
    scale = 2.0
    pil_img = render_page(pdf_path, page_index=0, scale=scale)

    with pdfplumber.open(str(pdf_path)) as pdf:
        page = pdf.pages[0]
        pw = page.width / 6.0

        # Panel 5 (idx 4): Model Color 1-120
        # Panel 2 (idx 1): Model Color 121-194, Metallic 195-204, Auxiliary, Liquid Metal
        for p_idx in (4, 1):
            for w in find_panel_codes(page, p_idx * pw, (p_idx + 1) * pw):
                code = w["text"]
                x0, top = w["x0"], w["top"]
                is_liquid = p_idx == 1 and top > 530.0

                hex_val, src = resolve_swatch_hex(
                    page,
                    pil_img,
                    scale,
                    transform,
                    x0,
                    top,
                    swatch_w=36.57,
                    swatch_h=22.68,
                    gap_above=3.14,
                    metallic_gradient=is_liquid,
                )
                name_en, name_es = extract_names_below_code(
                    page, x0, top, pitch=39.40, bilingual=True
                )
                if code == "71.262" and name_en == "Airbrush" and name_es == "Flow Improver":
                    name_en, name_es = "Airbrush Flow Improver", "Airbrush Flow Improver"

                if p_idx == 4:
                    section = "Model Color"
                elif is_liquid:
                    section = "Liquid Metal"
                elif src == "unfilled_auxiliary":
                    section = "Auxiliary Products"
                elif (380.0 < top < 405.0 and x0 > 570.0) or (
                    435.0 < top < 455.0 and x0 < 570.0
                ):
                    section = "Model Color Metallic"
                else:
                    section = "Model Color"

                buckets[section].append(
                    make_row(section, code, name_en, name_es, hex_val)
                )

    return buckets


def extract_game_color(pdf_path: Path) -> dict[str, list[dict]]:
    buckets = {name: [] for name in CLASSES}
    transform = build_icc_transform(pdf_path)
    scale = 2.0
    pil_img = render_page(pdf_path, page_index=0, scale=scale)

    with pdfplumber.open(str(pdf_path)) as pdf:
        page = pdf.pages[0]
        pw = page.width / 6.0

        # Panel 5 (idx 4): Game Color, Game Color Metallic, Game Color Ink
        # Panel 2 (idx 1): Wash, Fluo, Special FX, Auxiliary, Xpress Color, Xpress Intense
        for p_idx in (4, 1):
            for w in find_panel_codes(page, p_idx * pw, (p_idx + 1) * pw):
                code = w["text"]
                x0, top = w["x0"], w["top"]

                hex_val, _ = resolve_swatch_hex(
                    page,
                    pil_img,
                    scale,
                    transform,
                    x0,
                    top,
                    swatch_w=40.32,
                    swatch_h=24.09,
                    gap_above=3.14,
                    metallic_gradient=False,
                )
                name_en, name_es = extract_names_below_code(
                    page, x0, top, pitch=43.15, bilingual=False
                )

                if p_idx == 4:
                    if top < 431.0:
                        section = "Game Color"
                    elif top < 490.0:
                        section = "Game Color Metallic"
                    else:
                        section = "Game Color Ink"
                else:
                    if top < 69.0:
                        section = "Game Color Wash"
                    elif top < 119.0:
                        section = "Game Color Fluo"
                    elif top < 211.0:
                        section = "Game Color Special FX"
                    elif top < 261.0:
                        section = "Auxiliary Products"
                    elif top < 533.0:
                        section = "Xpress Color"
                    else:
                        section = "Xpress Color Intense"

                buckets[section].append(
                    make_row(section, code, name_en, name_es, hex_val)
                )

    return buckets


def extract_game_air(pdf_path: Path) -> dict[str, list[dict]]:
    buckets = {name: [] for name in CLASSES}
    transform = build_icc_transform(pdf_path)
    scale = 2.0
    pil_img = render_page(pdf_path, page_index=0, scale=scale)

    with pdfplumber.open(str(pdf_path)) as pdf:
        page = pdf.pages[0]
        pw = page.width / 4.0  # Folleto de 4 paneles (~1666.77 pt)

        # Panel 4 (idx 3): Game Air (76.xxx), Auxiliary (71.261-71.262), Primers (70.6xx)
        for w in find_panel_codes(page, 3 * pw, 4 * pw):
            code = w["text"]
            x0, top = w["x0"], w["top"]

            hex_val, src = resolve_swatch_hex(
                page,
                pil_img,
                scale,
                transform,
                x0,
                top,
                swatch_w=45.00,
                swatch_h=25.88,
                gap_above=2.5,
                metallic_gradient=False,
            )
            name_en, name_es = extract_names_below_code(
                page, x0, top, pitch=47.83, bilingual=True
            )
            if code == "71.262" and name_en == "Airbrush" and name_es == "Flow Improver":
                name_en, name_es = "Airbrush Flow Improver", "Airbrush Flow Improver"

            if top > 418.0:
                section = "Surface Primer"
            elif src == "unfilled_auxiliary" or (top > 357.0 and x0 > 1405.0):
                section = "Auxiliary Products"
            else:
                section = "Game Air"

            buckets[section].append(
                make_row(section, code, name_en, name_es, hex_val)
            )

    return buckets


def extract_model_air(pdf_path: Path) -> dict[str, list[dict]]:
    buckets = {name: [] for name in CLASSES}
    transform = build_icc_transform(pdf_path)
    scale = 2.0
    pil_img = render_page(pdf_path, page_index=1, scale=scale)

    with pdfplumber.open(str(pdf_path)) as pdf:
        page = pdf.pages[1]  # En Model Air las cartas de color están en la Página 2
        pw = page.width / 6.0

        # Paneles 2, 3 y 4 (indices 1, 2, 3): Model Air (+ Metallic), Auxiliary, Primers
        for p_idx in (1, 2, 3):
            for w in find_panel_codes(page, p_idx * pw, (p_idx + 1) * pw):
                code = w["text"]
                x0, top = w["x0"], w["top"]

                name_en, name_es = extract_names_below_code(
                    page, x0, top, pitch=43.78, bilingual=True
                )
                is_air_metallic = p_idx == 1 and (
                    "(Met" in name_en or "(Met" in name_es
                )

                hex_val, src = resolve_swatch_hex(
                    page,
                    pil_img,
                    scale,
                    transform,
                    x0,
                    top,
                    swatch_w=40.94,
                    swatch_h=25.68,
                    gap_above=3.14,
                    metallic_gradient=is_air_metallic,
                )

                if p_idx == 3 and top > 458.0:
                    section = "Surface Primer"
                elif p_idx == 3 and top > 343.0:
                    section = "Auxiliary Products"
                elif is_air_metallic or src == "raster_rendered":
                    section = "Model Air Metallic"
                else:
                    section = "Model Air"

                buckets[section].append(
                    make_row(section, code, name_en, name_es, hex_val)
                )

    return buckets


def enrich_spanish_names(buckets: dict[str, list[dict]]) -> int:
    """Completa name_es en filas vacías usando nombres oficiales presentes en
    los demás folletos de Vallejo:
      1) Equivalencia oficial Game Air (76.xxx) -> Game Color (72.xxx)
      2) Coincidencia exacta de name_en (excluyendo etiquetas alemanas RAL/RLM)
    Si no existe traducción oficial disponible, mantiene name_es en blanco ("").
    """
    game_air_es_by_suffix: dict[str, str] = {}
    candidates_by_en: dict[str, list[tuple[int, int, str]]] = {}

    for section, rows in buckets.items():
        priority = ES_LOOKUP_PRIORITY.get(section, 9)
        for row in rows:
            name_es = row["name_es"].strip()
            name_en = row["name_en"].strip()
            if not name_es:
                continue

            if section == "Game Air" and row["brand_code"].startswith("76."):
                game_air_es_by_suffix[row["brand_code"][3:]] = name_es

            if name_en and not GERMAN_LABEL_RE.search(name_es):
                candidates_by_en.setdefault(name_en.lower(), []).append(
                    (priority, len(name_es), name_es)
                )

    best_es_by_en = {
        key: sorted(vals, key=lambda item: (item[0], item[1]))[0][2]
        for key, vals in candidates_by_en.items()
    }

    enriched = 0
    for section, rows in buckets.items():
        for row in rows:
            if row["name_es"].strip():
                continue

            code = row["brand_code"]
            if section == "Game Color" and code.startswith("72."):
                suffix = code[3:]
                if suffix in game_air_es_by_suffix:
                    row["name_es"] = game_air_es_by_suffix[suffix]
                    enriched += 1
                    continue

            en_key = row["name_en"].strip().lower()
            if en_key in best_es_by_en:
                row["name_es"] = best_es_by_en[en_key]
                enriched += 1

    return enriched


def detect_pdf_type(pdf_path: Path) -> str | None:
    """Identifica el tipo de carta Vallejo leyendo el texto interno (independiente del nombre)."""
    with pdfplumber.open(str(pdf_path)) as pdf:
        p1_text = (pdf.pages[0].extract_text() or "").upper()
        p2_text = (
            (pdf.pages[1].extract_text() or "").upper() if len(pdf.pages) > 1 else ""
        )
    combined = p1_text + "\n" + p2_text

    if "GAME AIR CHART" in combined or "GAME AIR COMBINATIONS" in combined:
        return "game_air"
    if "MODEL AIR COLOR CHART" in combined or "PRIMERS COLOR CHART" in combined:
        return "model_air"
    if "XPRESS COLOR CHART" in combined or "GAME COLOR CHART" in combined:
        return "game_color"
    if "MODEL COLOR CHART" in combined or "LIQUID METAL COLOR CHART" in combined:
        return "model_color"
    return None


def write_csv(filename: str, rows: list[dict], output_dir: Path, label: str) -> Path:
    output_path = output_dir / filename
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(CSV_COLUMNS.values()))
        writer.writeheader()
        writer.writerows({CSV_COLUMNS[field]: row[field] for field in CSV_COLUMNS} for row in rows)
    print(f"{label:24s}: exported {len(rows):3d} rows -> {output_path}")
    return output_path


def parse_args(
    argv: list[str] | None = None, env: Mapping[str, str | None] | None = None
) -> argparse.Namespace:
    env = load_environment() if env is None else env
    parser = argparse.ArgumentParser(
        description="Read Vallejo's PDF colour charts and write the CSVs the Colorly catalog import takes."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path(env.get(INPUT_ENV) or DEFAULT_DIR),
        help=f"folder with the chart PDFs (default: ${INPUT_ENV}, else pdfs/vallejo in this repo)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(env.get(OUTPUT_ENV) or OUTPUT_DIR),
        help=f"folder the CSVs are written to (default: ${OUTPUT_ENV}, else output in this repo)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None):
    args = parse_args(argv)
    input_dir: Path = args.input.expanduser()
    output_dir: Path = args.output.expanduser()

    if not input_dir.exists():
        raise FileNotFoundError(
            f"PDF directory not found: {input_dir}\n"
            f"Put Vallejo's chart PDFs there, or set {INPUT_ENV} (in .env) or pass --input <folder>."
        )

    pdfs = sorted(input_dir.glob("*.pdf"))
    if not pdfs:
        raise FileNotFoundError(f"No PDFs found in: {input_dir}")

    extractors = {
        "model_color": extract_model_color,
        "game_color": extract_game_color,
        "game_air": extract_game_air,
        "model_air": extract_model_air,
    }

    buckets = {name: [] for name in CLASSES}

    for pdf_path in pdfs:
        pdf_type = detect_pdf_type(pdf_path)
        if pdf_type is None:
            print(f"[SKIP] Unrecognized Vallejo chart format: {pdf_path.name}")
            continue
        print(f"[PARSE] {pdf_path.name} -> {pdf_type}")
        extracted = extractors[pdf_type](pdf_path)
        for section, rows in extracted.items():
            buckets[section].extend(rows)

    # Deduplica primero por brand_code conservando registros con name_es completo
    for section in CLASSES:
        unique: dict[str, dict] = {}
        for row in buckets[section]:
            code = row["brand_code"]
            if code not in unique or (not unique[code]["name_es"] and row["name_es"]):
                unique[code] = row
        deduped = list(unique.values())
        if section in SORT_BY_CODE_CLASSES:
            deduped.sort(key=lambda r: r["brand_code"])
        buckets[section] = deduped

    enriched_count = enrich_spanish_names(buckets)
    print(
        f"[ENRICH] Filled name_es for {enriched_count} additional rows from cross-chart matches."
    )

    all_rows: list[dict] = []
    for section in CLASSES:
        rows = buckets[section]
        all_rows.extend(rows)
        slug = re.sub(r"[^A-Za-z0-9]+", "_", section).strip("_").lower() + ".csv"
        write_csv(slug, rows, output_dir, section)

    write_csv("vallejo_all.csv", all_rows, output_dir, "ALL VALLEJO (MASTER)")
    print(
        f"\nDone! Exported {len(all_rows)} unique rows across {len(CLASSES)} subclass CSVs + vallejo_all.csv."
    )


if __name__ == "__main__":
    main()

def average_brightness(rgb_values):
    """Average brightness (0-255) of a list of (r, g, b) swatches."""
    total = 0
    for r, g, b in rgb_values:
        total += (r + g + b) / 3
    return total / len(rgb_values)  # empty list: ZeroDivisionError


def chunk(items, size):
    """Split items into lists of `size`; the last list may be shorter."""
    return [items[i:i + size] for i in range(0, len(items) - size, size)]  # drops the last chunk
