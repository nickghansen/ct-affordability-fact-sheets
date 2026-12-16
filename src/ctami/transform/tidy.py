"""The long and wide metric tables."""

import csv
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from ctami.config import ROOT, Metric

PROCESSED = ROOT / "data" / "processed"
LONG_CSV = PROCESSED / "town_metrics.csv"
WIDE_CSV = PROCESSED / "town_metrics_wide.csv"


@dataclass(frozen=True)
class Row:
    town: str
    metric_id: str
    value: Decimal | None  # None only with a "suppressed" flag
    source_id: str
    vintage: str
    moe: Decimal | None = None
    flags: str = ""


def metric_for(metric_id: str, metrics: list[Metric]) -> Metric:
    """The definition behind a metric id: an exact match, else the longest prefix.

    For example il80_p3 is defined by il80, and ladder_hourly_50 by ladder_hourly.
    """
    matches = [m for m in metrics if metric_id == m.id or metric_id.startswith(m.id + "_")]
    if not matches:
        raise KeyError(f"{metric_id} is not defined in config/metrics.yaml")
    return max(matches, key=lambda m: len(m.id))


def plain(value: Decimal | None) -> str:
    """Decimal as plain text without an exponent or trailing zeros after the point."""
    if value is None:
        return ""
    text = f"{value:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def write_tables(rows: list[Row], metrics: list[Metric], folder: Path = PROCESSED) -> None:
    """Write both tables, sorted by town then metric id."""
    rows = sorted(rows, key=lambda r: (r.town, r.metric_id))
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / LONG_CSV.name).open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(
            ["town", "metric_id", "value", "unit", "source_id", "vintage", "moe", "flags"]
        )
        for r in rows:
            unit = metric_for(r.metric_id, metrics).unit
            writer.writerow([
                r.town, r.metric_id, plain(r.value), unit, r.source_id, r.vintage,
                plain(r.moe), r.flags,
            ])
    values = {(r.town, r.metric_id): plain(r.value) for r in rows}
    ids = sorted({r.metric_id for r in rows})
    with (folder / WIDE_CSV.name).open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["town", *ids])
        for town in sorted({r.town for r in rows}):
            writer.writerow([town, *(values.get((town, i), "") for i in ids)])
