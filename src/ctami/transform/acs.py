"""Housing cost burden from the ACS, with margins of error."""

import json
from decimal import Decimal

from ctami.config import Build, Source
from ctami.numbers import round_to, store_percent, to_decimal
from ctami.snapshots import read_pinned
from ctami.transform.tidy import Row

Z90 = Decimal("1.645")  # ACS margins of error are at the 90% level
# table -> (cells at 30% or more, cells under 30%). "Not computed" is in neither.
CELLS = {
    "renters_cost_burdened": ("B25070", [7, 8, 9, 10], [2, 3, 4, 5, 6]),
    "owners_cost_burdened": (
        "B25091", [8, 9, 10, 11, 19, 20, 21, 22], [3, 4, 5, 6, 7, 14, 15, 16, 17, 18],
    ),
}


def sum_cells(record: dict, table: str, cells: list[int]) -> tuple[Decimal, Decimal]:
    """Add cells. Margin of error = square root of the sum of squared margins.

    Census advises counting the margin only once when several cells are zero.
    """
    total, squares, zero_margins = Decimal(0), Decimal(0), [Decimal(0)]
    for cell in cells:
        estimate = to_decimal(record[f"{table}_{cell:03}E"])
        margin = to_decimal(record[f"{table}_{cell:03}M"])
        if estimate < 0 or margin < 0:
            raise ValueError(f"{record['NAME']}: {table} cell {cell} is not a number")
        total += estimate
        if estimate == 0:
            zero_margins.append(margin)
        else:
            squares += margin**2
    return total, (squares + max(zero_margins) ** 2).sqrt()


def burden_share(record: dict, table: str, burdened: list[int], other: list[int]):
    """Percent of households paying 30% or more, and its margin of error.

    Share = burdened / (burdened + other). Margin for a share, from the Census
    handbook: sqrt(moe_n^2 - share^2 x moe_d^2) / d, with + if that is negative.
    Returns None when no household has a computed share.
    """
    part, part_moe = sum_cells(record, table, burdened)
    whole, whole_moe = sum_cells(record, table, burdened + other)
    if whole == 0:
        return None
    share = part / whole
    inside = part_moe**2 - share**2 * whole_moe**2
    if inside < 0:
        inside = part_moe**2 + share**2 * whole_moe**2
    return share * 100, inside.sqrt() / whole * 100


def read_records(build: Build, source: Source) -> dict[tuple[str, str], dict]:
    """The Census replies as {(table, GEOID): {cell: value}}."""
    records = {}
    for table in ("B25070", "B25091"):
        header, *rows = json.loads(read_pinned(build, source.id, f"{table}.json"))
        for row in rows:
            record = dict(zip(header, row))
            records[table, record["GEO_ID"].split("US")[1]] = record
    return records


def acs_rows(build: Build, source: Source, towns: list[dict]) -> list[Row]:
    """Cost burden for every town, flagged where the estimate is unreliable."""
    records = read_records(build, source)
    result = []
    for town in towns:
        for metric_id, (table, burdened, other) in CELLS.items():
            record = records[table, town["new_geoid"]]
            if not record["NAME"].startswith(f"{town['town']} town,"):
                raise ValueError(f"{town['town']}: ACS row is for {record['NAME']}")
            answer = burden_share(record, table, burdened, other)
            if answer is None:
                row = Row(town["town"], metric_id, None, source.id, source.vintage,
                          flags="suppressed: no households")
            else:
                share, moe = answer
                value, flag = store_percent(share), ""
                if moe > build.acs_max_moe:
                    value, flag = None, "suppressed: margin of error too large"
                elif (
                    share == 0
                    or moe / Z90 / share > build.acs_max_cv
                    or moe > build.acs_caution_moe
                ):
                    flag = "unreliable"
                row = Row(town["town"], metric_id, value, source.id, source.vintage,
                          round_to(moe, "0.1"), flag)
            result.append(row)
    return result
