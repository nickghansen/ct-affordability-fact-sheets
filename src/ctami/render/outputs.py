"""The methodology PDF, the spreadsheet, and the checksum list."""

import csv
import json
from pathlib import Path

from ctami.config import ROOT, Config
from ctami.numbers import format_dollars
from ctami.render.typst import compile_pdf
from ctami.render.wording import ladder_method
from ctami.snapshots import sha256
from ctami.transform.statewide import statewide_values
from ctami.transform.tidy import LONG_CSV, plain
from ctami.transform.towns import read_towns

TEMPLATE = ROOT / "templates" / "methodology.typ"


def methodology_data(config: Config) -> dict:
    """Everything printed in the methodology, taken from config/ and the pinned snapshots."""
    build, sales = config.build, config.build.sales
    pairs = ", then ".join(f"{first} and {last}" for first, last in sales.year_pairs)
    cited = {i for m in config.metrics + config.state_metrics for i in m.source_ids}
    town = next(t for t in read_towns() if t["town"] == "New Haven")
    example = {"geoid": town["new_geoid"], "oews_area": town["oews_area_code"]}
    state_page = next(
        s.check_url for s in config.sources if s.id == "hud_income_limits_state"
    )
    method = ladder_method(build.ladder)
    formulas = {"ami_1person": f"{method[0].upper()}{method[1:]}."}
    statewide = []
    for value in statewide_values(config):
        constant = config.constants.get(value.id)
        statewide.append({
            "label": value.label,
            "annual": format_dollars(value.annual),
            "calculation": value.calculation,
            "applies_to": value.applies_to,
            "where": f"{value.publisher}, {value.page_title}: {value.where_on_page}",
            "quote": value.quote,
            "url": value.citation_url if constant else state_page,
            "archived_url": value.archived_url if constant else "",
            "confirmed": f"{constant.confirmed_by}, {constant.accessed_on}" if constant else "",
        })
    return {
        "title": f"Methodology: Town Affordability Fact Sheets {build.flyer_year}",
        "copyright": build.branding.copyright_line,
        "org": build.branding.org_name,
        "towns": sorted(build.flyer_towns),
        "metrics": [
            {"label": m.label, "id": m.id, "formula": formulas.get(m.id, m.formula), "rounding": m.rounding,
             "rule": m.suppression_rule or "", "sources": ", ".join(m.source_ids)}
            for m in config.metrics + config.state_metrics
        ],
        "statewide": statewide,
        "sources": [
            {"id": s.id, "citation": s.citation_text, "url": s.check_url.format(**example) if s.check_url else s.url,
             "notes": s.notes + (" The link shows New Haven." if "{" in s.check_url else ""),
             "use": "Printed on flyers" if s.id in cited else "Used for matching and checks",
             "snapshot": f"data/raw/{s.id}/{build.snapshots[s.id]}" if s.id in build.snapshots
             else "data/manual/ (see README there)"}
            for s in config.sources
        ],
        "rules": [
            f"Home sales count these types: {', '.join(sales.residential_types)}. Records with no "
            "residential type are left out.",
            "A sale with any assessor non-use code is left out, because the state marks its price "
            "as an unreliable guide to value. Codes: "
            + "; ".join(f"{code} {name}" for code, name in sorted(sales.non_use_codes.items()))
            + ".",
            "Sale years run October through September, as the state collects them, and are named "
            "by the year they end in: 2019 is October 2018 through September 2019.",
            "Some towns are missing a whole year, often during a property revaluation. Each town "
            f"uses the first of these pairs in which both years are complete: {pairs}. A year is "
            f"complete if it has usable sales in all 12 months and at least {sales.min_sales} in "
            "total. If no pair is complete, no price is printed. Do not rank towns that use "
            "different pairs against each other.",
            "A median price can also move because a different mix of homes sold.",
            "Census percentages are estimates from a sample. A caution is printed if the "
            f"coefficient of variation is above {build.acs_max_cv} or the margin of error is above "
            f"{plain(build.acs_caution_moe)} points. Above {plain(build.acs_max_moe)} points, the "
            "figure is left out.",
            "Rounding is always half up. The spreadsheet keeps percents to four decimals, and "
            "flyers round those to a whole percent.",
            "Some towns in one HUD area have different income limits. Each flyer uses the limits "
            "HUD publishes for that town.",
        ],
    }


def write_methodology(config: Config, out: Path) -> Path:
    path = out / "json" / "methodology.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(methodology_data(config), indent=2, sort_keys=True, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")
    pdf = out / "pdf" / "Methodology.pdf"
    compile_pdf(TEMPLATE, pdf, config.build.pdf_date, {"data": f"/{path.relative_to(ROOT)}"})
    return pdf


def write_spreadsheet(config: Config, out: Path) -> Path:
    """One row per flyer town. Each metric with any flag also gets a "<metric>_flags" column."""
    wanted = set(config.build.flyer_towns)
    with LONG_CSV.open(encoding="utf-8", newline="") as file:
        rows = [row for row in csv.DictReader(file) if row["town"] in wanted]
    cells, columns = {}, set()
    for row in rows:
        for suffix, key in (("", "value"), ("_moe", "moe"), ("_flags", "flags")):
            if row[key] or key == "value":
                cells[row["town"], row["metric_id"] + suffix] = row[key]
                columns.add(row["metric_id"] + suffix)
    path = out / f"ct_town_affordability_{config.build.flyer_year}.csv"
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["town", *sorted(columns)])
        for town in sorted(wanted):
            writer.writerow([town, *(cells.get((town, c), "") for c in sorted(columns))])
    return path


def write_checksums(paths: list[Path], out: Path) -> Path:
    """SHA-256 of every output, so anyone can confirm they rebuilt the same files."""
    path = out / "SHA256SUMS"
    lines = [f"{sha256(p.read_bytes())}  {p.relative_to(out)}" for p in sorted(paths)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path
