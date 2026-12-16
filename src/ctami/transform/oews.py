"""Annual median wages for the fixed list of occupations."""

import json

from ctami.config import Config, Source
from ctami.numbers import to_decimal
from ctami.snapshots import manifest_names, read_pinned
from ctami.transform.tidy import Row

ANNUAL_MEDIAN = "13"


def series_id(area_code: str, soc_code: str) -> str:
    """OEUM + area + all industries (000000) + occupation + annual median."""
    return f"OEUM{area_code}000000{soc_code.replace('-', '')}{ANNUAL_MEDIAN}"


def wage_rows(config: Config, source: Source, towns: list[dict]) -> list[Row]:
    """BLS's published annual median wage for each town's OEWS area."""
    wages = {}
    for name in manifest_names(config.build, source.id):
        reply = json.loads(read_pinned(config.build, source.id, name))
        if reply["status"] != "REQUEST_SUCCEEDED":
            raise ValueError(f"{name}: BLS replied {reply['status']}")
        for series in reply["Results"]["series"]:
            values = [d["value"] for d in series["data"] if d["year"] == source.vintage[:4]]
            wages[series["seriesID"]] = values[0] if values else ""
    rows = []
    for town in towns:
        for occupation in config.occupations:
            text = wages[series_id(town["oews_area_code"], occupation.soc_code)]
            published = text.replace(".", "", 1).isdigit()
            rows.append(Row(
                town["town"], f"wage_{occupation.soc_code}",
                to_decimal(text) if published else None, source.id, source.vintage,
                flags="" if published else "suppressed: not published by BLS",
            ))
    return rows
