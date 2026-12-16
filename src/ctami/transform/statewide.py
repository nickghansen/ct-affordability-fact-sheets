"""Statewide numbers shown on every flyer, each with its full citation."""

import csv
import json
from dataclasses import astuple, dataclass, fields
from decimal import Decimal
from pathlib import Path

from ctami.config import Build, Config
from ctami.numbers import to_decimal
from ctami.snapshots import read_pinned
from ctami.transform.tidy import PROCESSED, plain

STATEWIDE_CSV = PROCESSED / "statewide_values.csv"


@dataclass(frozen=True)
class Statewide:
    id: str
    label: str
    annual: Decimal
    published_value: Decimal
    calculation: str
    applies_to: str
    publisher: str
    page_title: str
    citation_url: str
    where_on_page: str
    quote: str
    effective_date: str
    accessed_on: str
    archived_url: str
    confirmed_by: str


def state_median(limit_50: Decimal) -> Decimal:
    """HUD's published statewide 1-person 50% limit x 2."""
    return limit_50 * 2


def statewide_values(config: Config) -> list[Statewide]:
    """Hand-entered constants turned into yearly amounts, plus the HUD state median."""
    build: Build = config.build
    periods = {"hour": build.hours_per_year, "month": Decimal(12), "year": Decimal(1)}
    values = []
    for constant_id, c in config.constants.items():
        times = periods[c.published_per]
        values.append(Statewide(
            constant_id, c.label, c.published_value * times, c.published_value,
            f"{c.published_value} per {c.published_per} x {times}", c.applies_to, c.publisher,
            c.page_title, c.citation_url, c.where_on_page, c.quote, str(c.effective_date),
            str(c.accessed_on), c.archived_url, c.confirmed_by,
        ))

    source = next(s for s in config.sources if s.id == "hud_income_limits_state")
    data = json.loads(read_pinned(build, source.id, "statedata.json"))["data"]
    if (data["statecode"], data["year"]) != ("CT", str(build.flyer_year)):
        raise ValueError("HUD statewide file is for the wrong state or year")
    limit = to_decimal(data["very_low"]["il50_p1"])
    metric = next(m for m in config.state_metrics if m.id == "state_median_1person")
    snapshot = build.snapshots[source.id]
    values.append(Statewide(
        metric.id, metric.label, state_median(limit), limit, f"{limit} x 2",
        "1-person household, Connecticut", source.publisher, source.title, source.url,
        "Field data.very_low.il50_p1", f'"il50_p1":{limit}', source.vintage,
        snapshot.split("/")[1][:10], f"data/raw/{source.id}/{snapshot}/statedata.json",
        "checked by pipeline",
    ))
    return sorted(values, key=lambda v: v.id)


def write_statewide(values: list[Statewide], path: Path = STATEWIDE_CSV) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow([field.name for field in fields(Statewide)])
        for value in values:
            writer.writerow([plain(v) if isinstance(v, Decimal) else v for v in astuple(value)])
