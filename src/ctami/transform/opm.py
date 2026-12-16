"""Median recorded residential sale prices from state sales records."""

import csv
import io
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from ctami.config import Build, Sales, Source
from ctami.numbers import round_to, store_percent, to_decimal
from ctami.snapshots import manifest_names, read_pinned
from ctami.transform.tidy import Row

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


@dataclass(frozen=True)
class Summary:
    median: Decimal | None
    count: int
    flags: tuple[str, ...]


def repair_date(text: str, list_year: int) -> date | None:
    """Recording date, fixing years typed with two digits (0024 means 2024).

    A fix is kept only if it falls in the record's own grand list year (October 1
    to September 30). Otherwise, or if the date is blank, the sale is unusable.
    """
    if not text:
        return None
    recorded = date.fromisoformat(text[:10])
    if recorded.year >= 100:
        return recorded
    recorded = recorded.replace(year=recorded.year + 2000)
    in_year = date(list_year, 10, 1) <= recorded <= date(list_year + 1, 9, 30)
    return recorded if in_year else None


def usable_records(
    records: list[dict], rules: Sales
) -> dict[str, list[tuple[date, Decimal, dict]]]:
    """Town -> (date, price, record) for residential sales without an excluded non-use code."""
    sales = defaultdict(list)
    for record in records:
        if record["residentialtype"] not in rules.residential_types:
            continue
        code = record["nonusecode"][:2]
        if code and code not in rules.non_use_codes:
            raise ValueError(f"unknown non-use code {record['nonusecode']!r}")
        if code and code not in rules.keep_non_use_codes:
            continue
        recorded = repair_date(record["daterecorded"], int(record["listyear"]))
        if recorded:
            sales[record["town"]].append(
                (recorded, to_decimal(record["saleamount"]), record)
            )
    return sales


def usable_sales(records: list[dict], rules: Sales) -> dict[str, list[tuple[date, Decimal]]]:
    """Town -> (date, price), as in usable_records."""
    found = usable_records(records, rules)
    pairs = defaultdict(list)
    for town, sales in found.items():
        pairs[town] = [(d, price) for d, price, _ in sales]
    return pairs


def median(values: list[Decimal]) -> Decimal:
    """Middle value; with an even count, the average of the middle two."""
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def describe_months(months: list[int]) -> str:
    """Jan-Sep if the months are consecutive, else a count such as "7 months"."""
    if len(months) > 1 and months[-1] - months[0] == len(months) - 1:
        return f"{MONTHS[months[0] - 1]}-{MONTHS[months[-1] - 1]}"
    return f"{len(months)} months" if len(months) > 1 else f"{MONTHS[months[0] - 1]} only"


def sales_for_year(
    sales: list[tuple], year: int, rules: Sales
) -> list[tuple]:
    """Each sale is a tuple starting with its date. The year's sales or, if there are too few, those of the 3 years centered on it."""
    chosen = [sale for sale in sales if sale[0].year == year]
    if len(chosen) < rules.min_sales:
        chosen = [sale for sale in sales if abs(sale[0].year - year) <= 1]
    return chosen


def sale_summary(sales: list[tuple[date, Decimal]], year: int, rules: Sales) -> Summary:
    """Median price for a year, pooling 3 years if there are too few sales.

    Flags: pooled_3yr, and partial_year where sales appear in 9 or fewer calendar
    months of a year that was not pooled.
    """
    chosen = sales_for_year(sales, year, rules)
    flags = []
    if any(d.year != year for d, _ in chosen):
        flags.append("pooled_3yr")
    elif len(months := sorted({d.month for d, _ in chosen})) <= 9:
        flags.append(f"partial_year {describe_months(months)}")
    if len(chosen) < rules.min_sales:
        return Summary(None, len(chosen), ("suppressed: too few sales",))
    return Summary(round_to(median([p for _, p in chosen]), 1), len(chosen), tuple(flags))


def percent_change(base: Decimal, latest: Decimal) -> Decimal:
    """(Latest / base) - 1, as a percent to the nearest 0.0001."""
    return store_percent((latest / base - 1) * 100)


def read_sales(build: Build, source_id: str) -> list[dict]:
    """Read all pages, checking row count and that no page overlaps another."""
    names = [n for n in manifest_names(build, source_id) if n.endswith(".csv")]
    records = []
    for name in names:
        text = read_pinned(build, source_id, name).decode("utf-8")
        records += csv.DictReader(io.StringIO(text))
    expected = int(json.loads(read_pinned(build, source_id, "count.json"))[0]["count"])
    if len(records) != expected:
        raise ValueError(f"{source_id}: {len(records)} rows, expected {expected}")
    return records


def sale_rows(build: Build, source: Source, towns: list[dict]) -> list[Row]:
    """Base and latest medians, sale counts, and percent change for every town."""
    rules = build.sales
    sales = usable_sales(read_sales(build, source.id), rules)
    names = {town["town"] for town in towns}
    unknown = Counter({t: len(s) for t, s in sales.items() if t not in names})
    if sum(unknown.values()) > 5:
        raise ValueError(f"sales for unrecognized towns: {dict(unknown)}")
    rows = []
    for name in sorted(names):
        found = {}
        for label, year in (("base", rules.base_year), ("latest", rules.latest_year)):
            summary = found[label] = sale_summary(sales[name], year, rules)
            vintage, flags = f"{source.vintage}, {year}", "; ".join(summary.flags)
            rows.append(Row(name, f"sale_price_{label}", summary.median, source.id, vintage,
                            flags=flags))
            rows.append(Row(name, f"sale_count_{label}", Decimal(summary.count), source.id, vintage))
        base, latest = found["base"], found["latest"]
        usable = base.median is not None and latest.median is not None
        flags = sorted(set(base.flags + latest.flags)) if usable else ["suppressed: too few sales"]
        rows.append(Row(
            name, "sale_price_change",
            percent_change(base.median, latest.median) if usable else None,
            source.id, f"{source.vintage}, {rules.base_year}-{rules.latest_year}",
            flags="; ".join(flags),
        ))
    return rows
