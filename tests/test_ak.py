from pathlib import Path

import pytest

import ak
import extractor
import inputs

DOCUMENTS = sorted(extractor.AK_DIR.glob("*.pdf"))


def row(category, code):
    return ak.make_row(category, code, "x", 17, "Matte", "#000000")


@pytest.mark.parametrize(
    "color, category",
    [
        ((0xFF, 0xED, 0x00), "Intense"),
        ((0xEB, 0x60, 0x25), "Standard"),
        ((0xF0, 0x64, 0x22), "Standard"),  # the same orange, as the 2021 table prints it
        ((0x8E, 0xB5, 0xD6), "Pastel"),
        ((0x1C, 0x3F, 0x8B), "Metallic"),
        ((0x52, 0x43, 0x39), "Ink"),
        ((0xB2, 0xB1, 0xAF), "Auxiliary Products"),
    ],
)
def test_the_colour_of_the_type_cell_gives_the_category(color, category):
    assert ak.category_for("", color) == category


def test_the_text_of_the_type_cell_gives_the_category():
    assert [ak.category_for(text, (0, 0, 0)) for text in ("AFV", "FIG", "AIR")] == [
        "AFV Series", "Figure Series", "Air Series",
    ]


def test_an_unknown_type_stops_the_run():
    with pytest.raises(ValueError):
        ak.category_for("NAVY", (0, 0, 0))
    with pytest.raises(ValueError):
        ak.category_for("", (0, 200, 0))


@pytest.mark.parametrize(
    "category, name, finish",
    [
        ("Standard", "Matt Red", "Matte"),
        ("Metallic", "Gold", "Gloss"),
        ("Ink", "Sepia INK", "Satin"),
        ("Air Series", "RLM 04", "Matte"),
        ("Auxiliary Products", "Matte Medium", "Matte"),
        ("Auxiliary Products", "Gloss Medium", "Gloss"),
        ("Auxiliary Products", "Glaze Medium", ""),
    ],
)
def test_finish(category, name, finish):
    assert ak.finish_for(category, name) == finish


def test_a_name_on_two_lines_becomes_one():
    assert ak.clean_name("Emerald Metallic\nGreen") == "Emerald Metallic Green"
    assert ak.clean_name("IJA #27 Ao Midori iro (Blue-\nGreen)") == "IJA #27 Ao Midori iro (Blue-Green)"
    assert ak.clean_name("IJA #29 Ki Midori iro (Yel-\nlow-Green)") == "IJA #29 Ki Midori iro (Yellow-Green)"


def test_only_the_air_rows_come_from_the_table_that_has_them():
    dossier = [row("Standard", "AK11002")]
    table = [row("Standard", "AK11002"), row("Air Series", "AK11801")]
    assert [r["brand_code"] for r in ak.merge([table, dossier])] == ["AK11002", "AK11801"]


def test_a_missing_document_stops_the_run():
    with pytest.raises(FileNotFoundError):
        ak.merge([[row("Standard", "AK11002")]])
    with pytest.raises(FileNotFoundError):
        ak.merge([[row("Air Series", "AK11801")]])


def test_products_not_in_the_tables_are_added_once_and_are_valid():
    added = ak.add_products_not_in_the_tables([row("Primers", "AK11240")])
    assert len(added) == len(ak.NOT_IN_THE_TABLES)
    assert len(ak.add_products_not_in_the_tables(added)) == len(added)
    for product in added:
        assert ak.CODE_RE.fullmatch(product["brand_code"])
        assert product["range"] in ak.CATEGORIES
        assert (product["hex"] == "") == (product["range"] in ak.NO_COLOR_CATEGORIES)


def test_the_optional_files_fill_only_the_codes_they_list(tmp_path: Path):
    path = tmp_path / "names_es.csv"
    assert inputs.read_column(path, "nameEs") == {}
    path.write_text("brandCode,nameEs\nAK11002,Blanco Roto\n", encoding="utf-8")
    rows = [row("Standard", "AK11002"), row("Standard", "AK11003")]
    inputs.fill(rows, "name_es", inputs.read_column(path, "nameEs"), path.name)
    assert [r["name_es"] for r in rows] == ["Blanco Roto", ""]
    with pytest.raises(ValueError, match="AK99999"):
        inputs.fill(rows, "name_es", {"AK99999": "x"}, path.name)


def test_ak_has_its_own_input_folder():
    assert extractor.parse_args(["--brand", "ak"], env={extractor.AK_INPUT_ENV: "/ak"}).input == Path("/ak")
    assert extractor.parse_args(["--brand", "ak"], env={}).input == extractor.AK_DIR


@pytest.mark.skipif(not DOCUMENTS, reason="AK's PDFs are not in pdfs/ak (they are not committed)")
def test_the_real_documents(tmp_path: Path):
    rows = {r["brand_code"]: r for r in ak.run(extractor.AK_DIR, tmp_path)}
    assert len(rows) == 507
    assert all(r["name_en"] and len(r["name_en"]) <= 64 and len(r["name_es"]) <= 64 for r in rows.values())
    assert rows["AK11001"]["hex"] == "#FFFFFF"
    assert (rows["AK11204"]["name_en"], rows["AK11204"]["range"]) == ("Emerald Metallic Green", "Metallic")
    assert (rows["AK11233"]["name_en"], rows["AK11233"]["hex"]) == ("Glaze Medium", "")
    assert rows["AK11920"]["range"] == "Air Series"
    assert {r["range"] for r in rows.values() if not r["hex"]} == ak.NO_COLOR_CATEGORIES
