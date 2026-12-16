"""Share of households below the ALICE Threshold, from United For ALICE's data sheet."""

import io
from decimal import Decimal

import openpyxl

from ctami.config import Source
from ctami.numbers import store_percent, to_decimal
from ctami.transform.tidy import Row
from ctami.transform.towns import read_manual

FILE = "united_way_alice/2026 ALICE - Connecticut Data Sheet.xlsx"


def alice_share(row: dict) -> Decimal:
    """(Poverty households + ALICE households) / all households, percent to 0.0001."""
    below = to_decimal(row["Poverty.Households"]) + to_decimal(row["ALICE.Households"])
    return store_percent(below / to_decimal(row["Households"]) * 100)


def read_records(source: Source) -> dict[str, dict]:
    """Town rows for the source's data year, by GEOID, each with its "Sheet row" number."""
    workbook = openpyxl.load_workbook(io.BytesIO(read_manual(FILE)), read_only=True, data_only=True)
    header, *lines = workbook["Subcounty"].iter_rows(values_only=True)
    by_geoid = {}
    for number, line in enumerate(lines, start=2):
        record = dict(zip(header, line)) | {"Sheet row": number}
        if record["Type"] == "Sub_County" and str(record["Year"]) == source.vintage:
            if record["GEO.id2"] in by_geoid:
                raise ValueError(f"ALICE file lists {record['GEO.id2']} twice")
            by_geoid[record["GEO.id2"]] = record
    return by_geoid


def alice_rows(source: Source, towns: list[dict]) -> list[Row]:
    """One value per town for the source's data year, matched on new GEOID."""
    by_geoid = read_records(source)
    rows = []
    for town in towns:
        record = by_geoid[town["new_geoid"]]
        if not record["GEO.display_label"].startswith(f"{town['town']} town,"):
            raise ValueError(f"{town['town']}: ALICE row is for {record['GEO.display_label']}")
        share = alice_share(record)
        rows.append(Row(town["town"], "alice_below_threshold", share, source.id, source.vintage))
    return rows
