import csv

import pytest

import citadel


def line(**values):
    base = {
        "range": "Base", "brandCode": "21-01", "name": "x", "kind": "", "hex": "#102030", "hexLight": "", "listHex": "",
        "volumeMl": "", "barcode": "",
    }
    return {**base, **values}


@pytest.mark.parametrize(
    "values, color",
    [
        ({"listHex": "#FFFFFF"}, "#102030"),  # a flat published colour beats the older list
        ({"range": "Shade", "hexLight": "#FFFFFF", "listHex": "#AABBCC"}, "#AABBCC"),
        ({"range": "Shade", "hexLight": "#FFFFFF"}, "#102030"),
        ({"range": "Technical", "kind": "gloss", "hexLight": "#304050", "listHex": "#AABBCC"}, "#AABBCC"),
        ({"kind": "metal", "hexLight": "#FFFFFF", "listHex": "#AABBCC"}, "#AABBCC"),
        ({"kind": "metal", "hexLight": "#304050"}, "#203040"),
        ({"range": "Contrast", "hexLight": "#304050", "listHex": "#AABBCC"}, "#203040"),
        ({"range": "Technical", "kind": "medium", "hexLight": "#FFFFFF"}, ""),
        ({"range": "Glaze", "hex": "", "listHex": "#AABBCC"}, "#AABBCC"),
        ({"range": "Texture", "hex": ""}, ""),
    ],
)
def test_colour(values, color):
    assert citadel.color_for(line(**values)) == color


@pytest.mark.parametrize(
    "values, finish",
    [
        ({}, "Matte"),
        ({"kind": "metal"}, "Gloss"),
        ({"range": "Shade"}, "Satin"),
        ({"range": "Shade", "kind": "gloss"}, "Gloss"),
        ({"range": "Contrast"}, "Satin"),
        ({"range": "Technical", "kind": "medium", "name": "Ardcoat"}, "Gloss"),
        ({"range": "Technical", "kind": "medium", "name": "Lahmian Medium"}, ""),
    ],
)
def test_finish(values, finish):
    assert citadel.finish_for(line(**values)) == finish


def test_the_pot_size_is_the_line_s_or_the_range_s():
    assert citadel.make_row(line())["volume_ml"] == "12"
    assert citadel.make_row(line(range="Shade", volumeMl="24"))["volume_ml"] == "24"
    assert citadel.make_row(line(range="Glaze"))["volume_ml"] == ""


@pytest.mark.parametrize(
    "values", [{"range": "Foundation"}, {"kind": "shiny"}, {"name": ""}, {"barcode": "5011921187745"}, {"hex": "#12"}]
)
def test_an_unreadable_line_stops_the_run(values):
    with pytest.raises(ValueError):
        citadel.make_row(line(**values))


def test_one_paint_in_two_sizes_is_fine_but_a_shared_code_or_barcode_is_not():
    def rows(*lines):
        return [citadel.make_row(values) for values in lines]

    shade = {"range": "Shade", "brandCode": "24-14", "name": "Nuln Oil"}
    citadel.check(rows(line(**shade, volumeMl="18"), line(**shade, volumeMl="24")))
    with pytest.raises(ValueError, match="is both"):
        citadel.check(rows(line(name="a"), line(name="b")))
    with pytest.raises(ValueError, match="twice"):
        citadel.check(rows(line(), line()))
    with pytest.raises(ValueError, match="two lines"):
        citadel.check(rows(line(barcode="5011921187744"), line(brandCode="21-02", name="b", barcode="5011921187744")))


def test_run_writes_the_csv(tmp_path):
    with pytest.raises(FileNotFoundError):
        citadel.run(tmp_path, tmp_path)
    with open(tmp_path / citadel.PAINTS_FILE, "w", newline="") as handle:
        writer = csv.DictWriter(handle, line())
        writer.writeheader()
        writer.writerows([line(brandCode="", name="Old"), line(brandCode="21-27", name="Rakarth Flesh")])
    assert [row["name_en"] for row in citadel.run(tmp_path, tmp_path)] == ["Rakarth Flesh", "Old"]
    assert (tmp_path / "citadel_all.csv").read_text("utf-8-sig").splitlines()[1] == (
        "Citadel,Base,21-27,Rakarth Flesh,,#102030,Matte,12,"
    )
