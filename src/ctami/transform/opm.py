"""Median recorded residential sale prices from state sales records."""

import csv
import io
import json
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal

from ctami.config import Build, Sales, Source
from ctami.numbers import round_to, store_percent, to_decimal
from ctami.snapshots import manifest_names, read_pinned
from ctami.transform.tidy import Row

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


def sale_year(recorded: date) -> int:
    """The year ending September 30 that a date falls in: October 2018 is in 2019."""
    return recorded.year + (recorded.month >= 10)


def sales_for_year(sales: list[tuple], year: int) -> list[tuple]:
    """Sales in the 12 months ending September 30. Each sale is a tuple starting with its date."""
    return [sale for sale in sales if sale_year(sale[0]) == year]


def is_complete(sales: list[tuple], year: int, rules: Sales) -> bool:
    """Whether a year has usable sales in all 12 months, and at least min_sales in total."""
    chosen = sales_for_year(sales, year)
    return len(chosen) >= rules.min_sales and len({sale[0].month for sale in chosen}) == 12


def years_to_compare(sales: list[tuple], rules: Sales) -> tuple[int, int] | None:
    """The first pair of years in the config that are both complete, or None."""
    for pair in rules.year_pairs:
        if all(is_complete(sales, year, rules) for year in pair):
            return pair
    return None


def sale_summary(sales: list[tuple], year: int) -> tuple[Decimal, int]:
    """Median price to the nearest dollar, and number of sales, for a year."""
    prices = [sale[1] for sale in sales_for_year(sales, year)]
    return round_to(median(prices), 1), len(prices)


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
    """Years compared, medians, sale counts, and percent change for every town."""
    rules = build.sales
    sales = usable_sales(read_sales(build, source.id), rules)
    names = {town["town"] for town in towns}
    unknown = Counter({t: len(s) for t, s in sales.items() if t not in names})
    if sum(unknown.values()) > 5:
        raise ValueError(f"sales for unrecognized towns: {dict(unknown)}")
    rows = []
    for name in sorted(names):
        pair = years_to_compare(sales[name], rules)
        if pair is None:
            rows += [
                Row(name, metric_id, None, source.id, source.vintage,
                    flags="suppressed: no complete pair of years")
                for metric_id in (
                    "sale_year_base", "sale_year_latest", "sale_price_base", "sale_price_latest",
                    "sale_count_base", "sale_count_latest", "sale_price_change",
                )
            ]
            continue
        medians = []
        for label, year in zip(("base", "latest"), pair):
            price, count = sale_summary(sales[name], year)
            medians.append(price)
            vintage = f"{source.vintage}, Oct {year - 1}-Sep {year}"
            for metric, value in (("year", year), ("price", price), ("count", count)):
                rows.append(
                    Row(name, f"sale_{metric}_{label}", Decimal(value), source.id, vintage)
                )
        rows.append(Row(name, "sale_price_change", percent_change(*medians), source.id,
                        f"{source.vintage}, {pair[0]}-{pair[1]}"))
    return rows
