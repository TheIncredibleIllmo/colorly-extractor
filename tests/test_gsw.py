import numpy as np
import pytest

import extractor
import gsw

BROCHURES = [path for path in sorted(extractor.GSW_DIR.glob("*.pdf")) if gsw.is_brochure(path)]


def printed_products():
    """What the brochure prints for every product that needs a correction, in its order."""
    products = []
    for code, name, time in gsw.CORRECTIONS:
        if time == 2 and not any(p["code"] == code and p["name"] == name for p in products):
            products.append({"code": code, "name": name})
        products.append({"code": code, "name": name})
    return products


def test_corrections_give_each_product_its_own_code():
    corrected = {p["code"]: p["name"] for p in gsw.correct(printed_products())}
    assert corrected["1887"] == "Olive-Brown Ops"
    assert corrected["1858"] == "Yellow-Brown Ops"
    assert corrected["1606"] == "Burning Gold"
    assert corrected["1607"] == "Martian Green"
    assert [corrected[c] for c in ("2454", "2455", "2577")] == [
        "Chrome", "Chrome - Airbrush", "Black Chrome - Airbrush",
    ]


def test_a_correction_that_no_longer_applies_stops_the_run():
    with pytest.raises(ValueError, match="no longer apply"):
        gsw.correct([p for p in printed_products() if p["code"] != "321"])


def test_a_repeated_code_stops_the_run():
    with pytest.raises(ValueError, match="same code: 1778"):
        gsw.correct([*printed_products(), {"code": "1778", "name": "A"}, {"code": "1778", "name": "B"}])


def test_how_each_kind_of_swatch_gives_its_colour():
    fade = np.zeros((10, 100, 3), dtype=np.uint8)
    fade[:, :40] = (100, 0, 0)
    fade[:, 40:60] = (0, 200, 0)
    fade[:, 60:] = (255, 255, 255)
    assert gsw.swatch_color(fade, "dark") == "#640000"
    assert gsw.swatch_color(fade, "centre") == "#00C800"
    assert gsw.swatch_color(fade[:, :40], "flat") == "#640000"
    assert gsw.swatch_color(fade[:, 40:], "splash") == "#00C800"
    assert gsw.swatch_color(fade[:, 60:], "mean") == "#FFFFFF"


def product(code, kind):
    return {"code": code, "type": kind, "name": "x", "pixels": lambda how: np.zeros((4, 4, 3), dtype=np.uint8)}


@pytest.mark.parametrize(
    "code, kind, volume, finish, has_color",
    [
        ("1778", "ACRYLIC PAINTS", "17", "Matte", True),
        ("1740", "ACRYLIC PRIMERS", "60", "Matte", True),
        ("1743", "ACRYLIC PRIMERS", "60", "Gloss", True),
        ("3481", "DIPPING INKS", "60", "Satin", True),
        ("1744", "AUXILIARY PAINTS", "17", "Gloss", False),
        ("1748", "AUXILIARY PAINTS", "10", "", False),
        ("1718", "AUXILIARY PAINTS", "17", "", True),
        ("1673", "COLORSHIFT", "17", "Gloss", False),
        ("2582", "METAL FILTERS", "17", "Gloss", False),
    ],
)
def test_size_finish_and_colour(code, kind, volume, finish, has_color):
    row = gsw.make_row(product(code, kind))
    assert (row["volume_ml"], row["finish"], bool(row["hex"])) == (volume, finish, has_color)


def test_what_is_not_a_paint_is_left_out():
    assert gsw.make_row(product("2535", "AUXILIARY PAINTS")) is None


def test_a_folder_without_the_brochure_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="found 0"):
        gsw.run(tmp_path, tmp_path)


@pytest.mark.skipif(not BROCHURES, reason="Green Stuff World's brochure is not in pdfs/gsw")
def test_the_real_brochure(tmp_path):
    rows = {row["brand_code"]: row for row in gsw.run(extractor.GSW_DIR, tmp_path)}
    assert len(rows) == 284
    assert sum(not row["hex"] for row in rows.values()) == 28
    assert rows["1786"]["name_en"] == "Hellfire Red"
    assert rows["1786"]["hex"] == "#D31919"
    assert rows["2296"]["name_en"] == "Dark Earth"
    red, green, blue = bytes.fromhex(rows["1743"]["hex"][1:])
    assert max(red, green, blue) < 60
