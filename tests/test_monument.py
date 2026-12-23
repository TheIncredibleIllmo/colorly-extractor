from pathlib import Path

import pytest

import catalog_csv
import extractor
import monument
from tests.test_csv_contract import IMPORT_COLUMNS

CHARTS = [path for path in extractor.MONUMENT_DIR.glob("*.pdf") if monument.is_swatch_list(path)]


@pytest.mark.parametrize(
    "chart, full",
    [
        ("001", "MPA-001"), ("200", "MPA-200"), ("535", "MPA-535"), ("S49", "MPA-S49"), ("F06", "MPA-F06"),
        ("T08", "MPA-T08"), ("E001", "MEA-001"), ("P-002", "MPAP-002"), ("AMP-024", "AMP-024"), ("MWP-01", "MWP-01"),
    ],
)
def test_the_chart_code_becomes_the_one_on_the_bottle(chart, full):
    assert monument.full_code(chart) == full


@pytest.mark.parametrize("chart", ["", "1", "X01", "70.951", "S1"])
def test_an_unknown_code_stops_the_run(chart):
    with pytest.raises(ValueError):
        monument.full_code(chart)


@pytest.mark.parametrize(
    "section, code, finish",
    [
        ("Standard Colors", "MPA-001", "Matte"),
        ("Signature Series", "MPA-S13", "Satin"),
        ("Signature Series", "MPA-S14", "Gloss"),
        ("Signature Series", "MPA-S24", "Gloss"),
        ("Signature Series", "MPA-S22", "Matte"),
        ("Metallics", "MPA-025", "Gloss"),
        ("AMP Colors", "AMP-010", "Gloss"),
        ("Basing Textures", "MPA-T01", ""),
        ("Weathering Pigments", "MWP-01", ""),
    ],
)
def test_finish(section, code, finish):
    assert monument.finish_for(section, code) == finish


def test_textures_and_the_metallic_medium_have_no_colour():
    assert not monument.has_color("Basing Textures", "MPA-T01")
    assert not monument.has_color("Metallics", "MPA-033")
    assert monument.has_color("Metallics", "MPA-025")
    assert monument.has_color("Weathering Pigments", "MWP-01")


def word(text, x0, top):
    return {"text": text, "x0": x0, "top": top}


def test_a_name_reads_line_by_line_without_the_doubled_words():
    words = [word("White", 50, 40), word("White", 52, 41), word("Titanium", 45, 20), word("Bold", 50, 2)]
    assert monument.clean_name(words) == "Bold Titanium White"


def test_names_get_a_plain_apostrophe_and_the_chart_misspelling_is_fixed():
    assert monument.clean_name([word("Payne\u2019s", 10, 0), word("Grey", 10, 18)]) == "Payne's Grey"
    assert (
        monument.clean_name([word("Pthalo", 10, 0), word("Turquoise", 10, 18), word("Light", 10, 36)])
        == "Phthalo Turquoise Light"
    )


def test_products_missing_from_the_chart_are_added_once():
    rows = [
        monument.make_row("Primers", code, "x", 120, "Matte", hex_value)
        for code, hex_value in [("MPAP-002", "#0C0E0D"), ("MPAP-003", "#F7F7F2"), ("MPAP-005", "#444B50")]
    ]
    added = {row["brand_code"]: row for row in monument.add_products_not_on_the_chart(rows)}
    assert len(added) == 3 + len(monument.NOT_ON_THE_CHART)
    assert added["MPAP-013"]["hex"] == "#F7F7F2"
    assert added["MPAR-V01"]["hex"] == ""
    assert len(monument.add_products_not_on_the_chart(list(added.values()))) == len(added)


def test_barcodes_are_optional_and_checked(tmp_path: Path):
    path = tmp_path / "barcodes.csv"
    assert monument.read_barcodes(path) == {}
    path.write_text("brandCode,barcode\nMPA-001,628504411018\n")
    assert monument.read_barcodes(path) == {"MPA-001": "628504411018"}
    path.write_text("brandCode,barcode\nMPA-001,628504411019\n")
    with pytest.raises(ValueError, match="MPA-001"):
        monument.read_barcodes(path)


def test_the_barcode_column_is_one_the_import_accepts():
    assert set(catalog_csv.CSV_COLUMNS_WITH_BARCODE.values()) <= IMPORT_COLUMNS


def test_each_brand_has_its_own_input_folder():
    env = {extractor.INPUT_ENV: "/vallejo", extractor.MONUMENT_INPUT_ENV: "/monument"}
    assert extractor.parse_args([], env=env).input == Path("/vallejo")
    assert extractor.parse_args(["--brand", "monument"], env=env).input == Path("/monument")
    assert extractor.parse_args(["--brand", "monument"], env={}).input == extractor.MONUMENT_DIR


@pytest.mark.skipif(not CHARTS, reason="Monument's PDF is not in pdfs/monument (it is not committed)")
def test_the_real_chart():
    rows = {row["brand_code"]: row for row in monument.extract_swatch_list(CHARTS[0])}
    assert len(rows) == 227
    assert all(row["name_en"] for row in rows.values())
    assert rows["MPA-001"]["name_en"] == "Bold Titanium White"
    assert rows["MPA-001"]["hex"] == "#FFFFFF"
    assert rows["MWP-04"]["name_en"] == "Yellow Iron Oxide"
    assert {code for code, row in rows.items() if not row["hex"]} == {"MPA-033", *(f"MPA-T0{n}" for n in range(1, 9))}
