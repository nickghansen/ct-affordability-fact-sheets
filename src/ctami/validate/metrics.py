"""Checks on data/processed/town_metrics.csv."""

import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from ctami.config import Metric
from ctami.transform.tidy import metric_for


def metric_failures(long_csv: Path, towns: list[dict], metrics: list[Metric]) -> list[str]:
    """Completeness, plausible ranges, income limit ordering, and agreement within HUD areas."""
    if not long_csv.exists():
        return ["town_metrics.csv is missing: run `make transform`"]
    values: dict[str, dict[str, Decimal]] = defaultdict(dict)
    suppressed: dict[str, set[str]] = defaultdict(set)
    with long_csv.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row["value"]:
                values[row["metric_id"]][row["town"]] = Decimal(row["value"])
            elif row["flags"].startswith("suppressed"):
                suppressed[row["metric_id"]].add(row["town"])
    names = [town["town"] for town in towns]
    failures = []

    defined = {metric_for(metric_id, metrics).id for metric_id in values}
    absent = [f"`{m.id}` has no values for any town" for m in metrics if m.id not in defined]
    for metric_id, by_town in sorted(values.items()):
        missing = [name for name in names if name not in by_town and name not in suppressed[metric_id]]
        if missing:
            failures.append(f"`{metric_id}` is missing for {len(missing)} towns: {missing[:5]}")
        low, high = metric_for(metric_id, metrics).plausible_range
        for name, value in sorted(by_town.items()):
            if not low <= value <= high:
                failures.append(f"{name}: `{metric_id}` = {value} is outside {low} to {high}")
    if failures:
        return absent + failures

    for name in names:
        for size in range(1, 9):
            limits = [values[f"il{pct}_p{size}"][name] for pct in (30, 50, 80)]
            if not limits[0] < limits[1] < limits[2]:
                failures.append(f"{name}: limits for {size} people are not 30% < 50% < 80%")
        for pct in (30, 50, 80):
            by_size = [values[f"il{pct}_p{size}"][name] for size in range(1, 9)]
            if any(a >= b for a, b in zip(by_size, by_size[1:])):
                failures.append(f"{name}: {pct}% limits do not increase with household size")

    # These are set by area, so two towns in one area must never differ.
    for metric_id, area_column in (("ami_4person", "hud_area"), ("fmr_2br", "hud_rent_area")):
        seen = defaultdict(set)
        for town in towns:
            seen[town[f"{area_column}_name"]].add(values[metric_id][town["town"]])
        for area, found in sorted(seen.items()):
            if len(found) > 1:
                failures.append(f"`{metric_id}` differs between towns in {area}")
    return absent + failures


def limit_differences(long_csv: Path, towns: list[dict]) -> list[str]:
    """Name the HUD areas whose towns do not all have the same income limits.

    Not an error: HUD publishes it this way. But a flyer must not suggest that
    every town in such an area has the same limits.
    """
    if not long_csv.exists():
        return []
    limits: dict[str, dict[str, str]] = defaultdict(dict)
    with long_csv.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row["metric_id"].startswith(("il30_p", "il50_p", "il80_p")):
                limits[row["town"]][row["metric_id"]] = row["value"]
    areas: dict[str, dict[tuple, list[str]]] = defaultdict(lambda: defaultdict(list))
    for town in towns:
        values = limits[town["town"]]
        areas[town["hud_area_name"]][tuple(sorted(values.items()))].append(town["town"])
    notes = []
    for area, groups in sorted(areas.items()):
        if len(groups) > 1:
            described = "; ".join(", ".join(names) for names in sorted(groups.values()))
            notes.append(f"{area} has {len(groups)} sets of income limits: {described}")
    return notes


def flagged_values(long_csv: Path) -> list[str]:
    """One line per metric and flag, naming the towns."""
    if not long_csv.exists():
        return []
    towns = defaultdict(list)
    with long_csv.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            for flag in filter(None, row["flags"].split("; ")):
                towns[row["metric_id"], flag].append(row["town"])
    return [
        f"`{metric_id}` {flag}, {len(names)} towns: {', '.join(names)}"
        for (metric_id, flag), names in sorted(towns.items())
    ]
