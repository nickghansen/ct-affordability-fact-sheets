"""HUD metrics. Each formula here is the one described in config/metrics.yaml."""

import json
from decimal import Decimal

from ctami.config import Build, Source
from ctami.numbers import round_to, to_decimal
from ctami.snapshots import read_pinned
from ctami.transform.tidy import Row

SIZES = range(1, 9)
LIMITS = {30: "extremely_low", 50: "very_low", 80: "low"}


def published_limits(data: dict) -> dict[str, Decimal]:
    """HUD's median family income and 30/50/80% limits for 1-8 people, as published."""
    values = {"ami_4person": to_decimal(data["median_income"])}
    for pct, name in LIMITS.items():
        for size in SIZES:
            values[f"il{pct}_p{size}"] = to_decimal(data[name][f"il{pct}_p{size}"])
    return values


def published_fmr(record: dict) -> Decimal:
    """HUD's published 2-bedroom Fair Market Rent for the town's HUD area."""
    return to_decimal(record["Two-Bedroom"])


def hourly_wage(annual: Decimal, build: Build) -> Decimal:
    """Annual dollars / 2,080 hours, to the nearest cent."""
    return round_to(annual / build.hours_per_year, "0.01")


def affordable_monthly_cost(annual: Decimal, build: Build) -> Decimal:
    """Annual income x 0.30 / 12, to the nearest dollar."""
    return round_to(annual * build.affordable_share_of_income / 12, 1)


def housing_wage(fmr: Decimal, build: Build) -> Decimal:
    """Monthly rent x 12 / 0.30 / 2,080 hours, to the nearest cent."""
    return round_to(fmr * 12 / build.affordable_share_of_income / build.hours_per_year, "0.01")


def ladder_base(median: Decimal, limit_50: Decimal, build: Build) -> Decimal:
    """1-person 100% figure: HUD's published 1-person 50% limit x 2.

    If config/build.yaml selects four_person_median_x_factor, it is instead HUD
    median family income x 0.70, not rounded.
    """
    if build.ladder.method == "published_50_limit_doubled":
        return limit_50 * 2
    return median * build.ladder.one_person_factor


def ladder_rung(base: Decimal, pct: int, build: Build) -> Decimal:
    """1-person base x percent, to the nearest $50."""
    return round_to(base * pct / 100, build.ladder.round_to_dollars)


def town_values(limits: dict, fmr_record: dict, build: Build) -> dict[str, Decimal]:
    """Every HUD metric for one town."""
    values = published_limits(limits)
    low_1 = values["il80_p1"]
    values["il80_p1_hourly"] = hourly_wage(low_1, build)
    values["affordable_housing_cost_80_p1"] = affordable_monthly_cost(low_1, build)
    values["ami_1person"] = ladder_base(values["ami_4person"], values["il50_p1"], build)
    ladder = build.ladder
    for pct in range(ladder.first_pct, ladder.last_pct + 1, ladder.step_pct):
        rung = ladder_rung(values["ami_1person"], pct, build)
        values[f"ladder_{pct}"] = rung
        values[f"ladder_hourly_{pct}"] = hourly_wage(rung, build)
    values["fmr_2br"] = published_fmr(fmr_record)
    values["housing_wage_2br"] = housing_wage(values["fmr_2br"], build)
    return values


def hud_rows(build: Build, sources: dict[str, Source], towns: list[dict]) -> list[Row]:
    """HUD metrics for every town, after checking each reply is the one we asked for."""
    statedata = json.loads(read_pinned(build, "hud_fmr", "statedata.json"), parse_float=Decimal)
    fmr = {record["fips_code"]: record for record in statedata["data"]["counties"]}
    rows = []
    for town in towns:
        geoid = town["new_geoid"]
        reply = json.loads(
            read_pinned(build, "hud_income_limits", f"{geoid}.json"), parse_float=Decimal
        )
        limits = reply["data"]
        got = (limits["town_name"], limits["year"], limits["area_name"])
        want = (f"{town['town']} town", str(build.flyer_year), town["hud_area_name"])
        if got != want:
            raise ValueError(f"income limits for {geoid}: expected {want}, got {got}")
        for metric_id, value in town_values(limits, fmr[geoid], build).items():
            is_rent = metric_id in ("fmr_2br", "housing_wage_2br")
            source = sources["hud_fmr" if is_rent else "hud_income_limits"]
            rows.append(Row(town["town"], metric_id, value, source.id, source.vintage))
    return rows
