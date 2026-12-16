"""Turn one town's metrics into the JSON that templates/factsheet.typ lays out.

The template makes no decisions: every word, number and position comes from here.
"""

import csv
import json
import re
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from ctami.config import ROOT, Config
from ctami.numbers import format_dollars, round_to
from ctami.render import wording
from ctami.render.typst import compile_pdf
from ctami.transform.statewide import statewide_values
from ctami.transform.tidy import LONG_CSV
from ctami.transform.towns import read_towns
from ctami.validate import hard_failures

TEMPLATE = ROOT / "templates" / "factsheet.typ"

# Page 2 chart, in points. Income runs up the page in proportion to percent of AMI.
CHART_LOW, CHART_HIGH = 5, 155
POINTS_PER_PERCENT = Decimal("3.65")
LABEL_SPACING = Decimal("15.5")

DOUBLED = (
    "HUD does not publish a 1-person median. This is twice HUD’s 1-person very low income "
    "(50%) limit."
)


class Notes:
    """Numbers sources 1, 2, 3 and notes a, b, c in the order they are first cited."""

    def __init__(self, citations: dict[str, str]):
        self.citations = citations
        self.sources: list[str] = []
        self.remarks: list[str] = []
        self.on_page: list[tuple[str, str]] = []

    def new_page(self) -> None:
        self.on_page = []

    def _add(self, marker: str, text: str) -> str:
        if (marker, text) not in self.on_page:
            self.on_page.append((marker, text))
        return marker

    def source(self, source_id: str) -> str:
        text = self.citations[source_id]
        if text not in self.sources:
            self.sources.append(text)
        return self._add(str(self.sources.index(text) + 1), text)

    def remark(self, text: str) -> str:
        if text not in self.remarks:
            self.remarks.append(text)
        return self._add("abcdefghij"[self.remarks.index(text)], text)

    def page_list(self) -> list[dict[str, str]]:
        """Numbered sources first, then lettered notes."""
        ordered = sorted(self.on_page, key=lambda n: (not n[0].isdigit(), n[0].zfill(3)))
        return [{"marker": marker, "text": text} for marker, text in ordered]


def rich(text: str, *markers: str) -> list[dict[str, str]]:
    """Split "plain **bold** plain" into pieces, then append footnote markers."""
    pieces = []
    for i, part in enumerate(re.split(r"\*\*", text)):
        if part:
            pieces.append({"kind": "bold" if i % 2 else "plain", "text": part})
    if markers:
        pieces.append({"kind": "note", "text": ",".join(markers)})
    return pieces


def spread(positions: list[Decimal], gap: Decimal) -> list[Decimal]:
    """Move labels as little as possible so neighbors are at least gap apart.

    Positions must be sorted. Labels that would collide are grouped, and each
    group is centered on the average of where its members wanted to be.
    """
    groups: list[list[Decimal]] = []  # each holds its members' wanted starts
    for i, position in enumerate(positions):
        groups.append([position - gap * i])
        while len(groups) > 1 and _mean(groups[-2]) >= _mean(groups[-1]):
            last = groups.pop()
            groups[-1] += last
    flat = [_mean(group) for group in groups for _ in group]
    return [start + gap * i for i, start in enumerate(flat)]


def _mean(values: list[Decimal]) -> Decimal:
    return sum(values, Decimal(0)) / len(values)


def citations(config: Config) -> dict[str, str]:
    """Footnote text for every source, generated from the registry and constants."""
    texts = {source.id: source.citation_text for source in config.sources}
    for constant_id, c in config.constants.items():
        texts[constant_id] = f"{c.publisher}, {c.page_title}, {c.effective_date.year}. {c.citation_url}"
    return texts


def slug(town: str) -> str:
    return town.lower().replace(" ", "-")


def read_values(path: Path = LONG_CSV) -> tuple[dict, dict]:
    """Metric values and flags, each as {town: {metric id: ...}}."""
    values, flags = defaultdict(dict), defaultdict(dict)
    with path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            town, metric = row["town"], row["metric_id"]
            values[town][metric] = Decimal(row["value"]) if row["value"] else None
            flags[town][metric] = [f for f in row["flags"].split("; ") if f]
    return values, flags


def page_one(config: Config, town: dict, towns: list[dict], values: dict, flags: dict,
             notes: Notes) -> dict:
    name, v = town["town"], values[town["town"]]
    sales = config.build.sales
    limits, rent = "hud_income_limits", "hud_fmr"

    def price_markers() -> list[str]:
        markers = [notes.source("ct_opm_sales")]
        for label, year in (("base", sales.base_year), ("latest", sales.latest_year)):
            for flag in flags[name][f"sale_price_{label}"]:
                if flag == "pooled_3yr":
                    markers.append(notes.remark(wording.pooled_note(year)))
                elif flag.startswith("partial_year "):
                    months = flag.removeprefix("partial_year ")
                    markers.append(notes.remark(wording.partial_year_note(name, year, months)))
        return markers

    change = v["sale_price_change"]
    if change is None:
        headline = rich(
            f"Too few homes sell in {name} each year to report a reliable median sale price.",
            notes.source("ct_opm_sales"),
        )
    else:
        headline = rich(
            wording.price_headline(
                name, format_dollars(v["sale_price_base"]), sales.base_year,
                format_dollars(v["sale_price_latest"]), sales.latest_year, change,
            ),
            *price_markers(),
        )
    doubled = notes.remark(DOUBLED)
    ami = rich(
        f"{wording.possessive(name)} Area Median Income (AMI) is "
        f"{format_dollars(v['ami_4person'])} for a family of four, and about "
        f"{format_dollars(v['ami_1person'])} for an individual.",
        notes.source(limits), doubled,
    )
    low_income = [
        rich(f"1 person household = **{format_dollars(v['il80_p1'])}** "
             f"({format_dollars(v['il80_p1_hourly'], cents=True)}/hour)"),
        rich(f"2 person household = **{format_dollars(v['il80_p2'])}**"),
        rich(f"4 person household = **{format_dollars(v['il80_p4'])}**"),
    ]

    def share(metric: str, who: str) -> list[dict]:
        markers = [notes.source("census_acs5")]
        if "unreliable" in flags[name][metric]:
            markers.append(notes.remark(
                "Based on a small sample, so the margin of error is large. Use with caution."
            ))
        return rich(f"**{wording.whole_percent(v[metric])} of {who}**", *markers)

    groups = [("renters_cost_burdened", "renter households"),
              ("owners_cost_burdened", "homeowner households")]
    shares = [share(metric, who) for metric, who in groups if v[metric] is not None]
    burdens = [rich(
        f"One person earning HUD\u2019s low-income limit can afford "
        f"**{format_dollars(v['affordable_housing_cost_80_p1'])}/month** for rent and utilities.",
        notes.source(limits),
    )]
    if shares:
        joined = shares[0] + (rich(" and ") + shares[1] if len(shares) == 2 else [])
        missing = [who for metric, who in groups if v[metric] is None]
        why = [notes.remark(
            f"The Census sample of {missing[0]} in {name} is too small to report a figure."
        )] if missing else []
        burdens.append(joined + rich(
            " are cost burdened, meaning they spend 30% or more of their income on housing.", *why
        ))
    facts = [rich(
        f"**{wording.whole_percent(v['alice_below_threshold'])}** of {name} households are below "
        "the ALICE Threshold, meaning they struggle to afford basic living expenses.",
        notes.source("united_way_alice"),
    )]
    if change is not None:
        facts.append(rich(
            wording.price_fact(sales.base_year, sales.latest_year, change), *price_markers()
        ))
    facts.append(rich(
        f"To afford a 2-bedroom home at HUD’s Fair Market Rent of "
        f"{format_dollars(v['fmr_2br'])} a month, a person needs to earn "
        f"**{format_dollars(v['housing_wage_2br'], cents=True)} an hour**, working 40 hours a week.",
        notes.source(rent),
    ))
    area = [t["town"] for t in towns if t["hud_area_code"] == town["hud_area_code"]]
    limit_ids = [f"il{pct}_p{size}" for pct in (30, 50, 80) for size in range(1, 9)]
    sets = {tuple(values[t][i] for i in limit_ids) for t in area}
    area_text = wording.area_sentence(
        name, town["hud_area_name"], [t for t in area if t != name], len(sets) > 1
    )
    return {
        "headline": headline,
        "ami": ami,
        "low_income_intro": rich(
            f"A household in {name} is considered low-income if it earns no more than:",
            notes.source(limits),
        ),
        "low_income": low_income,
        "burdens": burdens,
        "facts": facts,
        "area": rich(area_text, notes.source(limits)),
        "notes": notes.page_list(),
    }


def page_two(config: Config, town: dict, v: dict, notes: Notes) -> dict:
    base = v["ami_1person"]
    top = CHART_HIGH * POINTS_PER_PERCENT

    def height(dollars: Decimal) -> Decimal:
        """Distance from the top of the chart to an income."""
        percent = dollars / base * 100
        if not CHART_LOW <= percent <= CHART_HIGH:
            raise ValueError(f"{town['town']}: ${dollars} is off the page 2 chart")
        return top - percent * POINTS_PER_PERCENT

    def points(value: Decimal) -> str:
        return str(round_to(value, "0.01"))

    ladder = config.build.ladder
    published = {v[f"il{pct}_p1"] for pct in (30, 50, 80)}
    notes.source("hud_income_limits")
    rungs = []
    for pct in range(ladder.last_pct, ladder.first_pct - 1, -ladder.step_pct):
        income = v[f"ladder_{pct}"]
        hourly = format_dollars(v[f"ladder_hourly_{pct}"], cents=True)
        rungs.append({
            "pct": pct,
            "income": f"{format_dollars(income)} ({hourly}/hr)",
            "is_hud_limit": income in published,
            "y": points(top - pct * POINTS_PER_PERCENT),
        })

    edges = [Decimal(CHART_LOW) * base / 100, v["il30_p1"], v["il50_p1"], v["il80_p1"]]
    bands = [
        {"label": label, "limit": f"up to {format_dollars(high)}",
         "top": points(height(high)), "bottom": points(height(low))}
        for label, low, high in zip(
            ("Extremely Low Income", "Very Low Income", "Low Income"), edges, edges[1:]
        )
    ]

    items = [(v[f"wage_{o.soc_code}"], o.label, "bls_oews_wages", False)
             for o in config.occupations if v[f"wage_{o.soc_code}"] is not None]
    for s in statewide_values(config):
        source = s.id if s.id in config.constants else "hud_income_limits_state"
        items.append((s.annual, s.label, source, True))
    items.sort(key=lambda item: (-item[0], item[1]))
    actual = [height(item[0]) for item in items]
    markers = [
        {"label": rich(
            f"{label} – **{format_dollars(dollars)}**", notes.source(source),
            *([notes.remark(DOUBLED)] if source == "hud_income_limits_state" else []),
        ),
         "highlight": highlight, "y": points(y), "label_y": points(label_y)}
        for (dollars, label, source, highlight), y, label_y
        in zip(items, actual, spread(actual, LABEL_SPACING))
    ]
    area = town["oews_area_name"]
    return {
        "chart_height": points(top - CHART_LOW * POINTS_PER_PERCENT),
        "row_height": points(ladder.step_pct * POINTS_PER_PERCENT),
        "rungs": rungs,
        "bands": bands,
        "markers": markers,
        "explainer": rich(
            f"100% of AMI for one person ({format_dollars(base)}) is computed as twice HUD’s "
            "published 1-person 50% limit. Rungs are rounded to the nearest $50; hourly pay "
            "assumes 2,080 hours a year. Rungs marked HUD equal a published HUD limit. Shaded "
            f"income bands use HUD’s published limits. Wages are medians for the {area} area.",
            notes.source("hud_income_limits"), notes.source("bls_oews_wages"),
        ),
        "notes": notes.page_list(),
    }


def build_data(config: Config, town: dict, towns: list[dict], values: dict, flags: dict) -> dict:
    """Everything the template needs for one town."""
    notes = Notes(citations(config))
    first = page_one(config, town, towns, values, flags, notes)
    notes.new_page()
    second = page_two(config, town, values[town["town"]], notes)
    return {
        "town": town["town"],
        "year": config.build.flyer_year,
        "branding": config.build.branding.model_dump(),
        "page1": first,
        "page2": second,
    }


def render(config: Config, wanted: list[str], out: Path = ROOT / "build") -> list[Path]:
    """Write JSON and PDF for each town. Refuses to run on data that fails validation."""
    failures = hard_failures(config)
    if failures:
        raise SystemExit("Not rendering: run `make validate` and fix:\n  " + "\n  ".join(failures))
    towns = read_towns()
    by_name = {town["town"]: town for town in towns}
    values, flags = read_values()
    paths = []
    for name in sorted(wanted):
        data = build_data(config, by_name[name], towns, values, flags)
        json_path = out / "json" / f"{slug(name)}.json"
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(
            json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8", newline="\n",
        )
        file_name = f"{name.replace(' ', '-')}-Affordability-Fact-Sheet-{config.build.flyer_year}.pdf"
        pdf = out / "pdf" / file_name
        compile_pdf(TEMPLATE, pdf, config.build.pdf_date, {"data": f"/{json_path.relative_to(ROOT)}"})
        paths.append(pdf)
    return paths
