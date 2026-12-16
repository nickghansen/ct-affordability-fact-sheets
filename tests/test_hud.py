"""HUD formulas against hand-worked answers, and checks that bad data is caught."""

from decimal import Decimal

import pytest

from ctami.config import load_config
from ctami.transform import hud
from ctami.transform.tidy import LONG_CSV, metric_for
from ctami.transform.towns import build_towns
from ctami.validate.metrics import limit_differences, metric_failures

CONFIG = load_config()
BUILD = CONFIG.build


@pytest.fixture(scope="module")
def towns():
    return build_towns(BUILD)


def test_formulas():
    assert hud.hourly_wage(Decimal(69750), BUILD) == Decimal("33.53")  # 33.5336...
    assert hud.affordable_monthly_cost(Decimal(69750), BUILD) == 1744  # 1743.75
    assert hud.housing_wage(Decimal(1969), BUILD) == Decimal("37.87")  # 37.8653...
    assert hud.ladder_rung(Decimal(87200), 80, BUILD) == 69750  # 69,760


def test_ladder_base_follows_the_configured_method():
    def base(method):
        ladder = BUILD.ladder.model_copy(update={"method": method})
        build = BUILD.model_copy(update={"ladder": ladder})
        return hud.ladder_base(Decimal(123200), Decimal(43600), build)

    assert base("published_50_limit_doubled") == 87200
    assert base("four_person_median_x_factor") == 86240


def test_metric_lookup_prefers_the_most_specific_definition():
    assert metric_for("ladder_80", CONFIG.metrics).id == "ladder"
    assert metric_for("ladder_hourly_80", CONFIG.metrics).id == "ladder_hourly"
    assert metric_for("il80_p1", CONFIG.metrics).id == "il80"
    assert metric_for("il80_p1_hourly", CONFIG.metrics).id == "il80_p1_hourly"
    with pytest.raises(KeyError):
        metric_for("unknown", CONFIG.metrics)


def test_hud_rent_and_income_areas_can_differ(towns):
    differ = [t["town"] for t in towns if t["hud_area_name"] != t["hud_rent_area_name"]]
    assert len(differ) == 13 and "Cheshire" in differ and "Branford" not in differ


def test_towns_in_one_area_with_different_limits_are_reported(towns):
    notes = limit_differences(LONG_CSV, towns)
    assert len(notes) == 4
    assert any("Colchester, Lebanon" in note for note in notes)


def test_branford_is_in_the_new_haven_area(towns):
    by_name = {t["town"]: t for t in towns}
    assert by_name["Branford"]["hud_area_name"] == "New Haven, CT MSA"
    assert by_name["Branford"]["hud_area_code"] != by_name["Hartford"]["hud_area_code"]


@pytest.mark.parametrize(
    "old, new, expected",
    [
        ("Branford,il80_p1,69750,", "Branford,il80_p1,1,", "outside"),
        ("Branford,il50_p1,43600,", "Branford,il50_p1,70000,", "not 30% < 50% < 80%"),
        ("Branford,il80_p2,79700,", "Branford,il80_p2,69750,", "do not increase"),
        ("Branford,fmr_2br,1969,", "Branford,fmr_2br,1970,", "differs between towns"),
        ("Branford,fmr_2br,", "Nowhere,fmr_2br,", "missing for 1 towns: ['Branford']"),
    ],
)
def test_validation_catches_bad_values(towns, tmp_path, old, new, expected):
    text = LONG_CSV.read_text(encoding="utf-8")
    old, new = "\n" + old, "\n" + new  # whole line start, so not "North Branford"
    assert text.count(old) == 1
    path = tmp_path / "long.csv"
    path.write_text(text.replace(old, new), encoding="utf-8")
    assert metric_failures(LONG_CSV, towns, CONFIG.metrics) == []
    assert any(expected in failure for failure in metric_failures(path, towns, CONFIG.metrics))
