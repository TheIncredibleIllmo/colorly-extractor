"""The finish and the bottle size written for each Vallejo paint (see the rules above finish_for in extractor.py)."""

import pytest

import extractor


@pytest.mark.parametrize(
    "section, name, expected",
    [
        ("Model Color", "White", "Matte"),
        ("Game Color", "Bloody Red", "Matte"),
        ("Game Air", "Dead White", "Matte"),
        ("Game Color Wash", "Sepia", "Matte"),
        ("Surface Primer", "Black Primer", "Matte"),
        ("Model Color Metallic", "Gold", "Gloss"),
        ("Game Color Metallic", "Gold", "Gloss"),
        ("Model Air Metallic", "Aluminium", "Gloss"),
        ("Liquid Metal", "Gold", "Gloss"),
        ("Game Color Ink", "Black", "Satin"),
        ("Game Color Fluo", "Fluorescent Red", "Satin"),
        ("Xpress Color", "Skeleton Bone", "Satin"),
        ("Xpress Color Intense", "Hexed Lichen", "Satin"),
    ],
)
def test_the_finish_follows_the_range(section, name, expected):
    assert extractor.finish_for(section, name) == expected


@pytest.mark.parametrize(
    "section, name, expected",
    [
        ("Auxiliary Products", "Gloss Varnish", "Gloss"),
        ("Auxiliary Products", "Glossy Medium", "Gloss"),
        ("Auxiliary Products", "Satin Varnish", "Satin"),
        ("Auxiliary Products", "Matt Varnish", "Matte"),
        ("Auxiliary Products", "Matte Medium", "Matte"),
        ("Game Color Metallic", "Satin Silver", "Satin"),  # a name that says the finish wins over the range
    ],
)
def test_a_finish_in_the_name_wins(section, name, expected):
    assert extractor.finish_for(section, name) == expected


def test_a_word_that_only_contains_matt_is_not_a_finish():
    assert extractor.finish_for("Liquid Metal", "Mattress Grey") == "Gloss"


@pytest.mark.parametrize(
    "section, code, hex_value, expected",
    [
        # what the charts state wins
        ("Liquid Metal", "77.701", "#C8A24A", "35"),
        ("Auxiliary Products", "70.400", "", "18"),
        ("Game Color Wash", "73.200", "#8C6129", "200"),
        ("Game Color Wash", "73.201", "#333034", "200"),
        # Model Color and Model Air: the charts say 18 ml, the project owner decided 17
        ("Model Color", "70.951", "#FFFFFF", "17"),
        ("Model Color Metallic", "70.801", "#C0A040", "17"),
        ("Model Air", "71.001", "#FFFFFF", "17"),
        ("Model Air Metallic", "71.062", "#AAAAAA", "17"),
        # a colour the charts give no size for is a 17 ml bottle
        ("Game Color Wash", "73.202", "#112233", "17"),
        ("Game Color", "72.001", "#FF0000", "17"),
        ("Game Air", "76.001", "#FFFFFF", "17"),
        ("Game Color Ink", "72.091", "#000000", "17"),
        ("Xpress Color", "72.401", "#123456", "17"),
        ("Surface Primer", "70.602", "#000000", "17"),
        # a clear product with no size in the charts has none
        ("Auxiliary Products", "70.510", "", ""),
    ],
)
def test_the_volume_is_what_the_charts_state_else_17_for_a_colour(section, code, hex_value, expected):
    assert extractor.volume_for(section, code, hex_value) == expected


def test_make_row_carries_both():
    row = extractor.make_row("Liquid Metal", "77.701", "Gold", "Oro", "#C8A24A")
    assert row["finish"] == "Gloss"
    assert row["volume_ml"] == "35"
