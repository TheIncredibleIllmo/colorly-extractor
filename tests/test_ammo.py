from collections import Counter

import numpy as np
import pytest

import ammo
import extractor

CHARTS = sorted(extractor.AMMO_DIR.glob("*.pdf"))


@pytest.mark.parametrize(
    "printed, name",
    [
        ("US DESERT TAN", "US Desert Tan"),
        ("GERMAN SAND BEIGE RAL8031", "German Sand Beige RAL 8031"),
        ("IDF SAND GREY ´73", "IDF Sand Grey '73"),
        ("DUNKELGELB DG III", "Dunkelgelb DG III"),
        ("HELLGRÜN / CHROMATE GREEN", "Hellgrün / Chromate Green"),
        ("PALE GREY (RLM 76)", "Pale Grey (RLM 76)"),
        ("RUSSIAN GREEN 4BO", "Russian Green 4BO"),
        ("THINNER AND  CLEANER", "Thinner and Cleaner"),
    ],
)
def test_names_lose_their_capitals_but_codes_keep_them(printed, name):
    assert ammo.clean_name(printed) == name


@pytest.mark.parametrize(
    "printed, name",
    [
        ("MARRON ALIMAÑA", "Marrón Alimaña"),
        ("GRIS COMILLO", "Gris Colmillo"),
        ("PIEL NO MUERTA", "Piel No Muerta"),
        ("MARINE VERDE OSCURO", "Verde Marino Oscuro"),
        ("Rosa Muerto", "Rosa Muerto"),
        ("VERDE HUEVO DE PATO", "Verde Huevo de Pato"),
    ],
)
def test_spanish_names_get_their_accents_back(printed, name):
    assert ammo.clean_spanish_name(printed) == name


@pytest.mark.parametrize(
    "category, code, name, finish",
    [
        ("ATOM", "ATOM-20029", "RED", "Matte"),
        ("ATOM", "ATOM-20162", "SATIN BLACK", "Satin"),
        ("ATOM", "ATOM-20020", "GOLD YELLOW", "Matte"),
        ("ATOM", "ATOM-20175", "AOTAKE GREEN", "Gloss"),
        ("ATOM", "ATOM-20500", "THINNER AND CLEANER", ""),
        ("Ionic", "IONIC-0054", "RED", "Satin"),
        ("Ionic", "IONIC-0021", "GOLDEN YELLOW", "Satin"),
        ("Ionic", "IONIC-0167", "STEEL SHADOW", "Satin"),
        ("Ionic", "IONIC-0179", "GOLD", "Gloss"),
    ],
)
def test_finish(category, code, name, finish):
    assert ammo.finish_for(category, code, name) == finish


def test_a_reference_printed_over_the_colour_does_not_change_it():
    cell = np.full((40, 200, 3), (200, 40, 40), dtype=np.uint8)
    cell[14:26, 60:140] = 255
    assert ammo.swatch_hex(cell) == "#C82828"


def test_a_missing_chart_or_a_repeated_code_stops_the_run():
    rows = [ammo.make_row("ATOM", "ATOM-20000", "MATT WHITE", "BLANCO MATE", "#FFFFFF")]
    with pytest.raises(ValueError, match="Expected 181 ATOM"):
        ammo.check(rows)
    with pytest.raises(ValueError, match="same code"):
        ammo.check(rows * 2)


@pytest.mark.skipif(len(CHARTS) < 2, reason="the charts are not committed")
def test_the_real_charts(tmp_path):
    rows = {row["brand_code"]: row for row in ammo.run(extractor.AMMO_DIR, tmp_path)}
    assert Counter(row["range"] for row in rows.values()) == {"ATOM": 181, "Ionic": 180}
    assert [code for code, row in rows.items() if not row["hex"]] == ["ATOM-20500"]
    assert (rows["ATOM-20018"]["name_es"], rows["ATOM-20018"]["hex"]) == ("Amarillo", "#FFD800")
    assert (rows["IONIC-0180"]["name_en"], rows["IONIC-0180"]["finish"]) == ("Brass", "Gloss")
    assert {row["volume_ml"] for row in rows.values()} == {"20"}
