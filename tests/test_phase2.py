"""Sales, ACS and wage transforms against hand-worked answers."""

from datetime import date
from decimal import Decimal

import pytest

from ctami.config import load_config
from ctami.transform import acs, alice, hud, oews, opm, statewide
from ctami.transform.build import all_rows
from ctami.transform.tidy import LONG_CSV, WIDE_CSV, write_tables
from ctami.transform.towns import build_towns

CONFIG = load_config()
RULES = CONFIG.build.sales


def test_committed_tables_match_a_fresh_build(tmp_path):
    write_tables(all_rows(CONFIG, build_towns(CONFIG.build)), CONFIG.metrics, tmp_path)
    for path in (LONG_CSV, WIDE_CSV):
        assert (tmp_path / path.name).read_bytes() == path.read_bytes()


def test_every_metric_names_a_real_function():
    for metric in CONFIG.metrics + CONFIG.state_metrics:
        found = [m for m in (acs, alice, hud, oews, opm, statewide) if callable(getattr(m, metric.function, None))]
        assert found, metric.id


def record(**changes):
    return {
        "town": "X", "listyear": "2023", "daterecorded": "2024-05-01T00:00:00.000",
        "saleamount": "100000", "residentialtype": "Condo", "nonusecode": "",
    } | changes


@pytest.mark.parametrize(
    "changes, kept",
    [
        ({}, 1),
        ({"nonusecode": "14 - Foreclosure"}, 0),
        ({"residentialtype": ""}, 0),
        ({"daterecorded": ""}, 0),
    ],
)
def test_sale_filters(changes, kept):
    assert len(opm.usable_sales([record(**changes)], RULES)["X"]) == kept


def test_unknown_non_use_code_stops_the_build():
    with pytest.raises(ValueError):
        opm.usable_sales([record(nonusecode="99 - New")], RULES)


def test_two_digit_years_are_repaired_only_within_the_list_year():
    assert opm.repair_date("0024-05-01T00:00:00.000", 2023) == date(2024, 5, 1)
    assert opm.repair_date("0024-11-01T00:00:00.000", 2023) is None
    assert opm.repair_date("2024-05-01T00:00:00.000", 2023) == date(2024, 5, 1)


def sales(year, count, price, months=12):
    return [(date(year, i % months + 1, 1), Decimal(price)) for i in range(count)]


def test_median():
    assert opm.median([Decimal(3), Decimal(1), Decimal(2)]) == 2
    assert opm.median([Decimal(1), Decimal(2)]) == Decimal("1.5")


def test_sale_summary_rules():
    enough = opm.sale_summary(sales(2024, 20, 100) + sales(2023, 50, 900), 2024, RULES)
    assert (enough.median, enough.count, enough.flags) == (100, 20, ())
    pooled = opm.sale_summary(sales(2024, 19, 100) + sales(2025, 30, 300), 2024, RULES)
    assert (pooled.median, pooled.count, pooled.flags) == (300, 49, ("pooled_3yr",))
    few = opm.sale_summary(sales(2024, 5, 100) + sales(2022, 50, 100), 2024, RULES)
    assert (few.median, few.count) == (None, 5)
    partial = opm.sale_summary(sales(2024, 40, 100, months=9), 2024, RULES)
    assert partial.flags == ("partial_year Jan-Sep",)
    assert opm.describe_months([1, 3, 4]) == "3 months"
    assert opm.describe_months([10]) == "Oct only"


def test_percent_change():
    assert opm.percent_change(Decimal(200), Decimal(300)) == 50
    assert opm.percent_change(Decimal(300), Decimal(200)) == Decimal("-33.3333")


def test_burden_share_and_margin():
    cells = {f"T_{i:03}{k}": "0" for i in (1, 2, 3) for k in "EM"}
    data = cells | {"NAME": "X", "T_001E": "30", "T_001M": "3", "T_002E": "70", "T_002M": "4"}
    share, moe = acs.burden_share(data, "T", [1], [2])
    assert share == 30
    # sqrt(3^2 - 0.3^2 * (3^2 + 4^2)) / 100 = sqrt(6.75) / 100
    assert round(moe, 4) == Decimal("2.5981")
    assert acs.burden_share(data, "T", [3], [3]) is None


def test_series_id():
    assert oews.series_id("0035300", "25-2021") == "OEUM003530000000025202113"


def test_alice_share():
    row = {"Households": 1000, "Poverty.Households": 100, "ALICE.Households": 255}
    assert alice.alice_share(row) == Decimal("35.5")


def test_statewide_values():
    values = {v.id: v for v in statewide.statewide_values(CONFIG)}
    assert values["ct_minimum_wage"].annual == Decimal("35235.2")  # 16.94 x 2,080
    assert values["max_ssi_benefit"].annual == 11928  # 994 x 12
    assert values["max_social_security_benefit"].annual == 49824  # 4,152 x 12
    assert values["state_median_1person"].annual == 90700  # 45,350 x 2
