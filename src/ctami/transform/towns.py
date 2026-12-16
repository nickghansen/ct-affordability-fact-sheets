"""Build data/reference/towns.csv, the table every other source is joined through."""

import csv
import io
import json
from pathlib import Path

import openpyxl

from ctami.config import ROOT, Build
from ctami.snapshots import read_pinned, sha256

TOWNS_CSV = ROOT / "data" / "reference" / "towns.csv"
MANUAL = ROOT / "data" / "manual"
OEWS_FILE = "bls_oews_areas/oews_area_by_region_2025-05.csv"
NONMETRO_CODE = "0900001"
COLUMNS = [
    "town", "old_geoid", "new_geoid", "legacy_county", "planning_region",
    "hud_area_code", "hud_area_name", "hud_rent_area_code", "hud_rent_area_name",
    "oews_area_code", "oews_area_name",
]


def parse_crosswalk(content: bytes) -> list[dict[str, str]]:
    """Read town rows from the Census crosswalk.

    Skips the glossary at the bottom and the "County subdivisions not defined"
    rows (code 00000), which are water, not towns.
    """
    rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig")), delimiter="|"))
    header = [name.split("\n")[0].strip() for name in rows[0]]
    records = [dict(zip(header, row)) for row in rows[1:] if len(row) == len(header)]
    return [
        {
            "town": record["COUSUB_NAMELSAD"].removesuffix(" town"),
            "old_geoid": record["OLD_COUSUB_GEOID"],
            "new_geoid": record["NEW_COUSUB_GEOID"],
            "legacy_county": record["OLD_COUNTY_NAMELSAD"],
            "planning_region": record["NEW_COUNTY_NAMELSAD"],
        }
        for record in records
        if record["COUSUBFP"] != "00000"
    ]


def parse_2020_codes(content: bytes) -> dict[str, str]:
    """Old GEOID -> town name, from the 2020 code list."""
    rows = csv.DictReader(io.StringIO(content.decode("utf-8-sig")), delimiter="|")
    return {
        row["STATEFP"] + row["COUNTYFP"] + row["COUSUBFP"]: row["COUSUBNAME"].removesuffix(" town")
        for row in rows
        if row["COUSUBFP"] != "00000"
    }


def parse_gazetteer(content: bytes) -> dict[str, str]:
    """New GEOID -> town name, from the Gazetteer."""
    rows = csv.DictReader(io.StringIO(content.decode("utf-8-sig")), delimiter="|")
    return {
        row["GEOID"]: row["NAME"].removesuffix(" town")
        for row in rows
        if not row["GEOID"].endswith("00000")
    }


def parse_metros(content: bytes) -> dict[str, tuple[str, str]]:
    """Connecticut planning region -> (metro code, metro title). Metropolitan areas only."""
    workbook = openpyxl.load_workbook(io.BytesIO(content), read_only=True)
    rows = [[str(v or "") for v in row] for row in workbook.active.iter_rows(values_only=True)]
    start = next(i for i, row in enumerate(rows) if "CBSA Code" in row)
    records = [dict(zip(rows[start], row)) for row in rows[start + 1 :]]
    return {
        r["County/County Equivalent"]: (r["CBSA Code"], r["CBSA Title"])
        for r in records
        if r["State Name"] == "Connecticut"
        and r["Metropolitan/Micropolitan Statistical Area"] == "Metropolitan Statistical Area"
    }


def read_manual(name: str, folder: Path = MANUAL) -> bytes:
    """Read a hand-supplied file, checking it against data/manual/SHA256SUMS."""
    lines = (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    expected = {path: digest for digest, path in (line.split("  ", 1) for line in lines)}[name]
    if not (folder / name).exists():
        raise FileNotFoundError(f"{name} is missing: data/manual/README.md says where to get it")
    content = (folder / name).read_bytes()
    if sha256(content) != expected:
        raise RuntimeError(f"{name} does not match data/manual/SHA256SUMS")
    return content


def parse_oews(content: bytes) -> dict[str, tuple[str, str]]:
    """Planning region -> (OEWS area code, OEWS area name)."""
    rows = csv.DictReader(io.StringIO(content.decode("utf-8")))
    return {r["planning_region"]: (r["oews_area_code"], r["oews_area_name"]) for r in rows}


def hud_area_code(name: str, geoid: str, metro_codes: dict[str, str]) -> str:
    """HUD's code for an area, or one we make where HUD has none.

    HUD codes only metropolitan areas. Otherwise the code is NONMETRO- plus the
    planning region's code, or plus the town's own GEOID where HUD treats a single
    town as its own "Exception Area".
    """
    own_area = name.endswith("Exception Area")
    return metro_codes.get(name, f"NONMETRO-{geoid if own_area else geoid[:5]}")


def add_hud_areas(build: Build, towns: list[dict[str, str]]) -> None:
    """Add each town's HUD income limit area and its HUD rent area.

    These differ for some towns: HUD treats them as separate areas for rents but
    as part of a larger area for income limits. `hud_area_*` is the income limit
    area, which is the one that defines AMI.
    """
    data = json.loads(read_pinned(build, "hud_fmr", "statedata.json"))["data"]
    metro_codes = {area["metro_name"]: area["code"] for area in data["metroareas"]}
    rent_records = {record["fips_code"]: record for record in data["counties"]}
    require_equal(
        "crosswalk and HUD towns",
        {t["new_geoid"]: t["town"] for t in towns},
        {g: r["town_name"].removesuffix(" town") for g, r in rent_records.items()},
    )
    for town in towns:
        geoid = town["new_geoid"]
        limits = json.loads(read_pinned(build, "hud_income_limits", f"{geoid}.json"))["data"]
        rent_area = rent_records[geoid]["metro_name"]
        town["hud_area_name"] = limits["area_name"]
        town["hud_area_code"] = hud_area_code(limits["area_name"], geoid, metro_codes)
        town["hud_rent_area_name"] = rent_area
        town["hud_rent_area_code"] = hud_area_code(rent_area, geoid, metro_codes)


def require_equal(label: str, ours: dict, theirs: dict) -> None:
    """Stop the build, naming the differences, if two sources disagree."""
    differences = sorted(set(ours.items()) ^ set(theirs.items()))
    if differences:
        raise ValueError(f"{label} disagree: {differences[:10]}")


def build_towns(build: Build) -> list[dict[str, str]]:
    """One row per town, sorted by name, cross-checked against independent files."""
    towns = parse_crosswalk(read_pinned(build, "census_ct_crosswalk", "crosswalk.txt"))
    require_equal(
        "crosswalk and 2020 codes",
        {t["old_geoid"]: t["town"] for t in towns},
        parse_2020_codes(read_pinned(build, "census_cousub_2020", "cousub2020.txt")),
    )
    require_equal(
        "crosswalk and 2025 Gazetteer",
        {t["new_geoid"]: t["town"] for t in towns},
        parse_gazetteer(read_pinned(build, "census_gazetteer_cousub", "gazetteer.txt")),
    )
    oews = parse_oews(read_manual(OEWS_FILE))
    require_equal(
        "OEWS areas and OMB metros",
        {r: (code[2:], name) for r, (code, name) in oews.items() if code != NONMETRO_CODE},
        parse_metros(read_pinned(build, "omb_cbsa_delineation", "delineation.xlsx")),
    )
    add_hud_areas(build, towns)
    for town in towns:
        town["oews_area_code"], town["oews_area_name"] = oews[town["planning_region"]]
    return sorted(towns, key=lambda t: t["town"])


def write_towns(towns: list[dict[str, str]], path: Path = TOWNS_CSV) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(towns)


def read_towns(path: Path = TOWNS_CSV) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))
