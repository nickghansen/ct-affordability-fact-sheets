"""Checks on the town crosswalk."""

import csv
from pathlib import Path


def town_failures(path: Path) -> list[str]:
    """Require 169 rows, unique names and codes, and no blank cells."""
    if not path.exists():
        return ["towns.csv is missing: run `make transform`"]
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    failures = []
    if len(rows) != 169:
        failures.append(f"towns.csv has {len(rows)} rows, expected 169")
    for column in ("town", "old_geoid", "new_geoid"):
        if len({row[column] for row in rows}) != len(rows):
            failures.append(f"towns.csv has duplicate values in `{column}`")
    for column in rows[0] if rows else []:
        blank = sum(not row[column] for row in rows)
        if blank:
            failures.append(f"towns.csv: `{column}` is blank for {blank} towns")
    return failures
