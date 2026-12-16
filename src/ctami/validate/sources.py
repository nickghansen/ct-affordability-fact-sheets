"""Checks that the data still matches where it came from."""

import csv
import re
import tempfile
from decimal import Decimal
from pathlib import Path

from ctami.config import Config, Constant
from ctami.transform.build import all_rows
from ctami.transform.tidy import LONG_CSV, metric_for, write_tables
from ctami.transform.towns import TOWNS_CSV, build_towns, write_towns

DOLLARS = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)")


def constant_failures(constants: dict[str, Constant]) -> list[str]:
    """Each hand-entered value must equal the last dollar amount in its quotes.

    The last, because some quotes show last year's amount first. A quote that spells the
    amount in words is skipped, but at least one quote must have it in figures.
    """
    failures = []
    for name, constant in sorted(constants.items()):
        found = [DOLLARS.findall(quote) for quote in (constant.quote, constant.second_quote)]
        amounts = [Decimal(each[-1].replace(",", "")) for each in found if each]
        if not amounts:
            failures.append(f"Constant `{name}`: neither quote has a dollar amount to check against")
        for amount in amounts:
            if amount != constant.published_value:
                failures.append(
                    f"Constant `{name}`: value is {constant.published_value}, but a quote says {amount}"
                )
    return failures


def table_failures(config: Config, towns_csv: Path = TOWNS_CSV, long_csv: Path = LONG_CSV) -> list[str]:
    """Rebuild both tables from the raw files and report any difference.

    This covers HUD areas and their member towns, every value, and every source label.
    """
    towns = build_towns(config.build)
    rows = all_rows(config, towns)
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        write_towns(towns, folder / towns_csv.name)
        write_tables(rows, config.metrics, folder)
        failures = _differences(towns_csv, folder / towns_csv.name)
        failures += _differences(long_csv, folder / LONG_CSV.name)
    for metric_id, source_id in sorted({(row.metric_id, row.source_id) for row in rows}):
        if source_id not in metric_for(metric_id, config.metrics).source_ids:
            failures.append(f"`{metric_id}` is labeled {source_id}, which metrics.yaml does not list")
    return failures


def _differences(saved: Path, rebuilt: Path) -> list[str]:
    """Name the first few rows that differ."""
    if saved.read_bytes() == rebuilt.read_bytes():
        return []
    tables = []
    for path in (saved, rebuilt):
        with path.open(encoding="utf-8", newline="") as file:
            tables.append({",".join(row) for row in csv.reader(file)})
    odd = sorted(tables[0] - tables[1])
    shown = "; ".join(odd[:3]) or "rows are missing or out of order"
    return [f"{saved.name} does not match the raw files ({len(odd)} rows differ): {shown}"]
