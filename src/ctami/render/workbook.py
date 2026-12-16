"""The Excel workbook: every flyer number beside a link to its official source.

Calculated numbers are live formulas. Each formula's answer, taken from the pipeline,
is stored with it so that previews and phones show numbers without recalculating.
"""

import csv
import io
import re
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote, urlencode

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ctami.config import Config, Sales
from ctami.render.factsheet import read_values
from ctami.render.wording import ladder_method, sale_years_note
from ctami.transform import acs, alice, opm
from ctami.transform.statewide import statewide_values
from ctami.transform.tidy import LONG_CSV
from ctami.transform.towns import read_towns

BLACK, BLUE, GREEN, LINK = "000000", "0000FF", "008000", "0563C1"
DOLLARS, CENTS, PERCENT, COUNT = "$#,##0", "$#,##0.00", "0%", "#,##0"
SALES_API = "https://data.ct.gov/resource/5mzw-sjtu"
NEWER_RENTS = (
    "https://www.huduser.gov/datasets/fmr/fmr2027/summary"
    "?year=2027&reporttype=county&states=9&counties={geoid}"
)


class Sheet:
    """Adds rows and remembers the answer to every formula."""

    def __init__(self, book: Workbook, title: str, headings: list[str], widths: list[int],
                 answers: dict):
        self.ws, self.answers = book.create_sheet(title), answers
        self.ws.append(headings)
        for number, width in enumerate(widths, start=1):
            self.ws.column_dimensions[get_column_letter(number)].width = width
        for cell in self.ws[1]:
            cell.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="100D49")
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        self.ws.row_dimensions[1].height = 32
        self.ws.freeze_panes = "B2"

    @property
    def next_row(self) -> int:
        return self.ws.max_row + 1

    def put(self, row: int, column: int, value, style: str = "", answer=None) -> None:
        """Write a cell. style is a number format; answer is what a formula works out to."""
        cell = self.ws.cell(row, column, value)
        color = BLACK
        if answer is not None:
            self.answers[self.ws.title, cell.coordinate] = answer
            color = GREEN if "!" in value else BLACK
        elif isinstance(value, (int, Decimal)):
            color = BLUE
        cell.font = Font(name="Arial", size=10, color=color)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        if style:
            cell.number_format = style

    def link(self, row: int, column: int, words: str, url: str) -> None:
        if not url:
            return
        if len(url) > 2000:
            raise ValueError(f"link too long for Excel: {url}")
        self.put(row, column, words)
        cell = self.ws.cell(row, column)
        cell.hyperlink = url
        cell.font = Font(name="Arial", size=10, color=LINK, underline="single")

    def add_filter(self) -> None:
        self.ws.auto_filter.ref = self.ws.dimensions


def sales_links(town: str, year: int, rules: Sales) -> tuple[str, str]:
    """Two data.ct.gov links: the state's own median and count, and the list of sales.

    The filters repeat opm.usable_sales: listed home types, no non-use code, and dates in
    the 12 months ending September 30. A few dates have a two-digit year (0024 for 2024), so
    both are matched.
    """
    if rules.keep_non_use_codes:
        raise ValueError("sales_links assumes every sale with a non-use code is excluded")
    types = ",".join(f"'{t}'" for t in rules.residential_types)
    dates = " or ".join(
        f"daterecorded between '{y - 1:04}-10-01T00:00:00' and '{y:04}-09-30T23:59:59'"
        for y in (year, year - 2000)
    )
    where = (f"where town='{town}' and nonusecode is null and residentialtype in({types}) "
             f"and ({dates})")
    columns = "serialnumber,listyear,daterecorded,town,saleamount,residentialtype"
    queries = (
        ("json", f"select median(saleamount) as median_price, count(*) as number_of_sales {where}"),
        ("csv", f"select {columns} {where} order by saleamount limit 50000"),
    )
    summary, listing = (
        f"{SALES_API}.{kind}?" + urlencode({"$query": query}, quote_via=quote)
        for kind, query in queries
    )
    return summary, listing


def build_workbook(config: Config) -> tuple[Workbook, dict]:
    """The workbook, and the answer to each formula as {(sheet, cell): number}."""
    build, rules = config.build, config.build.sales
    names = sorted(build.flyer_towns)
    towns = {t["town"]: t for t in read_towns()}
    values, flags = read_values()
    sources = {s.id: s for s in config.sources}
    book, answers = Workbook(), {}
    book.remove(book.active)
    start = book.create_sheet("Start here")

    def check_url(source_id: str, town: str) -> str:
        return sources[source_id].check_url.format(
            geoid=towns[town]["new_geoid"], oews_area=towns[town]["oews_area_code"]
        )

    glance = Sheet(book, "At a glance", [
        "Town", "Sale years compared (October to September)", "Median sale price, earlier year",
        "Median sale price, later year",
        "Change in price", "Renters cost burdened", "Homeowners cost burdened",
        "Below ALICE Threshold", "HUD area for income limits, FY 2026 (opens HUD's page)",
        "HUD area for rents, FY 2026 (opens HUD's page)",
    ], [18, 22, 16, 16, 13, 15, 15, 15, 28, 28], answers)
    numbers = Sheet(book, "Town numbers", [
        "Town", "Figure", "Value", "Open the source", "Second link", "What to look for",
        "How it is worked out", "Source", "Margin of error (points)", "Caution",
    ], [16, 34, 13, 24, 24, 48, 42, 42, 12, 46], answers)

    # The sheets behind the formulas.
    counts = Sheet(book, "Source counts", [
        "Town", "Renters paying 30%+", "Renters with a known share", "Owners paying 30%+",
        "Owners with a known share", "Households in poverty", "ALICE households",
        "All households", "Row in ALICE file",
    ], [18, 14, 14, 14, 14, 14, 14, 14, 12], answers)
    sold = Sheet(book, "Home sales", [
        "Town", "Year (October to September)", "Date recorded", "Sale price", "Type", "Serial number", "List year",
    ], [18, 15, 14, 14, 16, 14, 10], answers)

    census = acs.read_records(build, sources["census_acs5"])
    alice_records = alice.read_records(sources["united_way_alice"])
    sale_records = opm.usable_records(opm.read_sales(build, "ct_opm_sales"), rules)

    count_rows, sale_ranges = {}, {}
    compared = {n: (int(values[n]["sale_year_base"]), int(values[n]["sale_year_latest"]))
                for n in names}
    for name in names:
        geoid, row = towns[name]["new_geoid"], counts.next_row
        count_rows[name] = row
        counts.put(row, 1, name)
        column = 2
        for table, burdened, other in acs.CELLS.values():
            record = census[table, geoid]
            for cells in (burdened, burdened + other):
                counts.put(row, column, acs.sum_cells(record, table, cells)[0], COUNT)
                column += 1
        record = alice_records[geoid]
        for key in ("Poverty.Households", "ALICE.Households", "Households"):
            counts.put(row, column, record[key], COUNT)
            column += 1
        counts.put(row, column, record["Sheet row"], "0")
        for year in compared[name]:
            first = sold.next_row
            chosen = opm.sales_for_year(sale_records[name], year)
            for recorded, price, sale in sorted(
                chosen, key=lambda s: (s[0], s[2]["listyear"], s[2]["serialnumber"], s[1])
            ):
                at = sold.next_row
                for column, (value, style) in enumerate([
                    (name, ""), (str(year), ""), (recorded, "yyyy-mm-dd"), (price, DOLLARS),
                    (sale["residentialtype"], ""), (sale["serialnumber"], ""),
                    (sale["listyear"], ""),
                ], start=1):
                    sold.put(at, column, value, style)
            sale_ranges[name, year] = f"'Home sales'!D{first}:D{sold.next_row - 1}"

    def town_row(name, figure, formula, style, answer, link, second, look, how, source_id,
                 caution="", moe=None) -> int:
        row = numbers.next_row
        numbers.put(row, 1, name)
        numbers.put(row, 2, figure)
        if answer is None:
            numbers.put(row, 3, "Not reliable")
        else:
            numbers.put(row, 3, formula, style, answer)
        numbers.link(row, 4, *link)
        numbers.link(row, 5, *second)
        for column, text in ((6, look), (7, how), (8, sources[source_id].citation_text)):
            numbers.put(row, column, text)
        if moe is not None:
            numbers.put(row, 9, moe, '"±"0.0')
            numbers.ws.cell(row, 9).font = Font(name="Arial", size=10, color=BLACK)
        numbers.put(row, 10, caution or None)
        return row

    moes = read_margins()
    for name in names:
        v, f = values[name], flags[name]
        price_rows = []
        years = compared[name]
        usual = rules.year_pairs[0]
        years_note = sale_years_note(name, *years, usual) if years != tuple(usual) else ""
        for label, year in zip(("base", "latest"), years):
            metric = f"sale_price_{label}"
            summary, listing = sales_links(name, year, rules)
            place = sale_ranges[name, year]
            price_rows.append(town_row(
                name, f"Median recorded residential sale price, {year} (Oct {year - 1} to Sep {year})",
                f"=ROUND(MEDIAN({place}),0)", DOLLARS, v[metric],
                ("State's own median", summary), ("List of these sales (CSV)", listing),
                f"A line of plain text: median_price {v[metric]:f}, number_of_sales "
                f"{v[f'sale_count_{label}']:f}.",
                f"Middle price of the {v[f'sale_count_{label}']:,f} sales in "
                f"{place.replace(chr(39), '')}. Home sales without a non-use code.",
                "ct_opm_sales", years_note,
            ))
        base, latest = price_rows
        row = town_row(
            name, f"Change in sale price, {years[0]} to {years[1]}",
            f"=C{latest}/C{base}-1", PERCENT, v["sale_price_change"] / 100, ("", ""), ("", ""),
            "Uses the two prices above.", "Latest price / earlier price - 1.", "ct_opm_sales",
            years_note,
        )
        refs = [base, latest, row]
        at = count_rows[name]
        for metric, figure, top, bottom, look, how in (
            ("renters_cost_burdened", "Renters paying 30% or more of income for housing", "B", "C",
             "Add the four rows from 30.0 to 50.0 percent or more. Divide by "
             "Total minus Not computed.", "Renters paying 30%+ / renters with a known share."),
            ("owners_cost_burdened", "Homeowners paying 30% or more of income for housing", "D",
             "E", "Add the rows from 30.0 percent up, with and without a "
             "mortgage. Divide by Total minus both Not computed rows.",
             "Owners paying 30%+ / owners with a known share."),
        ):
            unreliable = "unreliable" in f[metric]
            caution = ("Based on a small sample, so the margin of error is large."
                       if unreliable else "")
            if v[metric] is None:
                caution = "The Census sample is too small to report a figure."
            url = check_url("census_acs5", name)
            table = acs.CELLS[metric][0]
            refs.append(town_row(
                name, figure, f"='Source counts'!{top}{at}/'Source counts'!{bottom}{at}", PERCENT,
                None if v[metric] is None else v[metric] / 100,
                (f"Census table {table}", url.replace("B25070", table)), ("", ""), look, how,
                "census_acs5", caution, moes[name, metric],
            ))
        record_row = alice_records[towns[name]["new_geoid"]]["Sheet row"]
        refs.append(town_row(
            name, "Households below the ALICE Threshold",
            f"=('Source counts'!F{at}+'Source counts'!G{at})/'Source counts'!H{at}", PERCENT,
            v["alice_below_threshold"] / 100,
            ("ALICE data sheet (Excel)", sources["united_way_alice"].url),
            ("ALICE Connecticut page", "https://www.unitedforalice.org/county-reports/connecticut"),
            f'Sheet "Subcounty", row {record_row}.',
            "(Households in poverty + ALICE households) / all households.", "united_way_alice",
        ))
        row = glance.next_row
        glance.put(row, 1, name)
        glance.put(row, 2, f"{years[0]} and {years[1]}")
        glance.link(row, 9, towns[name]["hud_area_name"], check_url("hud_income_limits", name))
        glance.link(row, 10, towns[name]["hud_rent_area_name"], check_url("hud_fmr", name))
        metrics = ("sale_price_base", "sale_price_latest", "sale_price_change",
                   "renters_cost_burdened", "owners_cost_burdened", "alice_below_threshold")
        for column, (metric, ref) in enumerate(zip(metrics, refs), start=3):
            if v[metric] is None:
                glance.put(row, column, "Not reliable")
            else:
                money = column < 5
                glance.put(row, column, f"='Town numbers'!C{ref}", DOLLARS if money else PERCENT,
                           v[metric] if money else v[metric] / 100)

    add_shared(config, book, answers, names, values, towns, check_url)
    for sheet in (numbers, counts, sold):
        sheet.add_filter()
    book.move_sheet("Source counts", 2)
    book.move_sheet("Home sales", 2)
    odd = [n for n in names if compared[n] != tuple(rules.year_pairs[0])]
    write_start(start, config, names, " and ".join(odd))
    return book, answers


def read_margins() -> dict[tuple[str, str], Decimal]:
    """Census margins of error as {(town, metric): points}."""
    with LONG_CSV.open(encoding="utf-8", newline="") as file:
        return {(r["town"], r["metric_id"]): Decimal(r["moe"])
                for r in csv.DictReader(file) if r["moe"]}


def require_same_areas(towns: list[dict]) -> None:
    """Towns may share figures only if HUD and BLS put them in the same areas.

    Equal numbers are not enough: two different areas can have the same limit by chance.
    """
    for column in ("hud_area_code", "hud_rent_area_code", "oews_area_code"):
        if len(found := {town[column] for town in towns}) > 1:
            raise ValueError(f"flyer towns are not all in one area: {column} has {sorted(found)}")


def add_shared(config, book, answers, names, values, towns, check_url) -> None:
    """Figures that are the same in every flyer town. Stops if any town differs."""
    require_same_areas([towns[name] for name in names])
    v = values[names[0]]
    shared_ids = [i for i in v if i.startswith(("ami_", "il", "ladder", "fmr", "housing", "wage"))]
    for name in names:
        if any(values[name][i] != v[i] for i in shared_ids):
            raise ValueError(f"{name} does not share the other towns' HUD and wage figures")
    build = config.build
    sources = {s.id: s for s in config.sources}
    shared = Sheet(book, "Shared numbers", [
        "Figure", "Value", "Published figure it comes from", "Open the source", "Second link",
        "What to look for", "How it is worked out", "Source", "Note",
    ], [40, 13, 15, 24, 24, 48, 38, 42, 46], answers)
    for text, number, how in (
        ("Assumption: paid hours in a year", build.hours_per_year, "40 hours x 52 weeks"),
        ("Assumption: share of income for housing", build.affordable_share_of_income,
         "The usual definition of affordable"),
    ):
        row = shared.next_row
        shared.put(row, 1, text)
        shared.put(row, 2, number, PERCENT if number < 1 else COUNT)
        shared.put(row, 7, how)
    hours, portion = "$B$2", "$B$3"

    def add(figure, formula, style, answer, published, published_style, link, second, look, how,
            source, note="") -> int:
        row = shared.next_row
        shared.put(row, 1, figure)
        shared.put(row, 2, formula.format(p=f"C{row}"), style, answer)
        shared.put(row, 3, published, published_style)
        shared.link(row, 4, *link)
        shared.link(row, 5, *second)
        for column, text in ((6, look), (7, how), (8, source), (9, note)):
            shared.put(row, column, text or None)
        return row

    place = "New Haven"
    hud = ("HUD income limits", check_url("hud_income_limits", place))
    rent = ("HUD Fair Market Rents", check_url("hud_fmr", place))
    none = ("", "")
    newer = ("Newer FY 2027 rents", NEWER_RENTS.format(geoid=towns[place]["new_geoid"]))
    newer_note = "The flyers use FY 2026. HUD has since published FY 2027 rents."
    cite = sources["hud_income_limits"].citation_text
    same = "As published."
    add("Area Median Income, family of four", "={p}", DOLLARS, v["ami_4person"], v["ami_4person"],
        DOLLARS, hud, none, "Median Family Income.", same, cite)
    if build.ladder.method == "published_50_limit_doubled":
        base_formula, base_from = "={p}*2", v["il50_p1"]
        base_look = "Very Low (50%) row, 1 person."
    else:
        base_formula, base_from = f"={{p}}*{build.ladder.one_person_factor}", v["ami_4person"]
        base_look = "Median Family Income."
    method = ladder_method(build.ladder)
    base_row = add("Area Median Income, 1 person", base_formula, DOLLARS, v["ami_1person"],
                   base_from, DOLLARS, hud, none, base_look, f"{method[0].upper()}{method[1:]}.",
                   cite, "HUD does not publish a 1-person median.")
    for size in (1, 2, 4):
        who = "1 person" if size == 1 else f"{size} people"
        add(f"Low-income limit (80%), {who}", "={p}", DOLLARS, v[f"il80_p{size}"],
            v[f"il80_p{size}"], DOLLARS, hud, none, f"Low (80%) row, {who}.", same, cite)
    add("Low-income limit as hourly pay, 1 person", f"=ROUND({{p}}/{hours},2)", CENTS,
        v["il80_p1_hourly"], v["il80_p1"], DOLLARS, hud, none, "Low (80%) row, 1 person.",
        "Published limit / 2,080 hours.", cite)
    add("Affordable monthly housing cost at the low-income limit, 1 person",
        f"=ROUND({{p}}*{portion}/12,0)", DOLLARS, v["affordable_housing_cost_80_p1"],
        v["il80_p1"], DOLLARS, hud, none, "Low (80%) row, 1 person.",
        "Published limit x 30% / 12 months.", cite)
    for pct, label, words in ((50, "Very low income limit (50%)", "Very Low (50%) row"),
                              (30, "Extremely low income limit (30%)", "Extremely Low row")):
        add(f"{label}, 1 person", "={p}", DOLLARS, v[f"il{pct}_p1"], v[f"il{pct}_p1"], DOLLARS,
            hud, none, f"{words}, 1 person.", same, cite)
    cite = sources["hud_fmr"].citation_text
    add("2-bedroom Fair Market Rent, FY 2026, per month", "={p}", DOLLARS, v["fmr_2br"], v["fmr_2br"],
        DOLLARS, rent, newer, "FY 2026 FMR row, Two-Bedroom.", same, cite, newer_note)
    add("Hourly pay needed for that rent", f"=ROUND({{p}}*12/{portion}/{hours},2)", CENTS,
        v["housing_wage_2br"], v["fmr_2br"], DOLLARS, rent, newer, "FY 2026 FMR row, Two-Bedroom.",
        "Rent x 12 / 30% / 2,080 hours.", cite, newer_note)
    area = towns[place]["oews_area_name"]
    for o in sorted(config.occupations, key=lambda o: o.label):
        wage = v[f"wage_{o.soc_code}"]
        if wage is not None:
            add(f"Median pay: {o.label}", "={p}", DOLLARS, wage, wage, DOLLARS,
                ("BLS wage table", check_url("bls_oews_wages", place)), none,
                f"Find {o.soc_code} on the page, then the annual median wage.", same,
                sources["bls_oews_wages"].citation_text,
                f"{area} area. The table is long and takes a few seconds to load.")
    for s in statewide_values(config):
        constant = config.constants.get(s.id)
        if constant:
            times = {"hour": f"*{hours}", "month": "*12", "year": ""}[constant.published_per]
            link, second = ("Official page", s.citation_url), ("Saved copy", s.archived_url)
            look = f'{s.where_on_page}. Look for "{s.quote}"'
            how = s.calculation if times else same
            cite = f"{s.publisher}, {s.page_title}."
        else:
            times, how = "*2", "Published limit x 2."
            link, second = ("HUD state income limits", sources["hud_income_limits_state"].check_url), none
            look = "Very Low-Income Limit table, 1-Person."
            cite = sources["hud_income_limits_state"].citation_text
        add(f"{s.label}, per year", "={p}" + times, DOLLARS, s.annual, s.published_value,
            CENTS if s.published_value < 100 else DOLLARS, link, second, look, how, cite,
            s.applies_to)

    ladder = Sheet(book, "Income ladder", [
        "Percent of median", "Yearly income, 1 person", "Hourly pay", "Open the source",
        "Equals a published HUD limit?",
    ], [14, 18, 14, 24, 24], answers)
    rules = build.ladder
    published = {v[f"il{pct}_p1"] for pct in (30, 50, 80)}
    for pct in range(rules.last_pct, rules.first_pct - 1, -rules.step_pct):
        row = ladder.next_row
        step = rules.round_to_dollars
        ladder.put(row, 1, Decimal(pct) / 100, PERCENT)
        ladder.put(row, 2, f"=ROUND('Shared numbers'!$B${base_row}*A{row}/{step},0)*{step}",
                   DOLLARS, v[f"ladder_{pct}"])
        ladder.put(row, 3, f"=ROUND(B{row}/'Shared numbers'!{hours},2)", CENTS,
                   v[f"ladder_hourly_{pct}"])
        ladder.link(row, 4, *hud)
        ladder.put(row, 5, "Yes" if v[f"ladder_{pct}"] in published else None)


def write_start(ws, config: Config, names: list[str], odd: str) -> None:
    """The first sheet: what is here and how to use it."""
    lines = [
        ("Housing affordability figures, with sources", "title"),
        (f"{len(names)} South Central Connecticut towns, {config.build.flyer_year}", ""),
        ("", ""),
        ("How to check a number", "head"),
        ("Find it on \"Town numbers\" or \"Shared numbers\" and click the link beside it. The "
         "\"What to look for\" column says where it is on the page that opens.", ""),
        ("", ""),
        ("What is on each sheet", "head"),
        ("At a glance: the town figures, one row per town, ready to copy.", ""),
        ("Town numbers: figures that differ by town, each with its link.", ""),
        ("Shared numbers: income limits, rent, pay and benefits. These are the same in all "
         f"{len(names)} towns.", ""),
        ("Income ladder: 20% to 150% of median income for one person.", ""),
        ("Source counts: household counts behind the percentages.", ""),
        ("Home sales: every sale behind the median prices.", ""),
        ("", ""),
        ("Colors", "head"),
        ("Blue numbers are copied from a source. Black and green numbers are formulas; green "
         "ones use another sheet.", ""),
        ("", ""),
        ("Before you publish", "head"),
        ("Read the Caution column on \"Town numbers\".", ""),
        ("Sale years run October through September, as the state collects them. 2019 means October "
         "2018 through September 2019.", ""),
        (f"Do not rank every town by price change. {odd} use different years, because the state's "
         "data is incomplete for the usual ones.", ""),
        ("All of these towns are in HUD's New Haven, CT area for fiscal year 2026. HUD redrew its "
         "Connecticut areas that year: Milford was in a separate Milford-Ansonia-Seymour area in "
         "2025, so older HUD tables will not match. Each town's HUD page is linked on \"At a "
         "glance\".", ""),
        ("Call these sale prices, not home values. They cover only homes that sold.", ""),
        ("Permission: United For ALICE's website terms ask for written consent before its "
         "content is republished. The terms are linked below.", ""),
        ("Official pages change. The figures here were collected on "
         f"{config.build.pdf_date.strftime('%B %-d, %Y')}.", ""),
    ]
    ws.column_dimensions["A"].width = 100
    ws.sheet_view.showGridLines = False
    for number, (text, kind) in enumerate(lines, start=1):
        cell = ws.cell(number, 1, text or None)
        size = {"title": 16, "head": 12}.get(kind, 10)
        cell.font = Font(name="Arial", size=size, bold=bool(kind), color="100D49")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    cell = ws.cell(len(lines) + 1, 1, "United For ALICE terms of use")
    cell.hyperlink = "https://www.unitedforalice.org/terms-of-use"
    cell.font = Font(name="Arial", size=10, color=LINK, underline="single")


def save_workbook(book: Workbook, answers: dict, path: Path, made_on: date) -> None:
    """Save with each formula's answer filled in, and nothing that varies between builds."""
    book.properties.creator = None
    book.calculation.fullCalcOnLoad = True
    raw = io.BytesIO()
    book.save(raw)
    stamp = f"{made_on.isoformat()}T00:00:00Z"
    filled = 0
    with zipfile.ZipFile(raw) as old, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as new:
        for name in sorted(old.namelist(), key=lambda n: (n != "[Content_Types].xml", n)):
            data = old.read(name)
            if name == "docProps/core.xml":
                data = re.sub(rb"\d{4}-\d\d-\d\dT[\d:.]+Z", stamp.encode(), data)
            sheet = re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", name)
            if sheet:
                title = book.sheetnames[int(sheet[1]) - 1]

                def fill(match, title=title):
                    nonlocal filled
                    filled += 1
                    return f"{match[1]}<v>{answers[title, match[2]]:f}</v></c>"

                data = re.sub(
                    r'(<c r="([A-Z]+\d+)"[^>]*><f>[^<]*</f>)<v\s*(?:/>|></v>)</c>',
                    fill, data.decode("utf-8"),
                ).encode("utf-8")
            info = zipfile.ZipInfo(name, (made_on.year, made_on.month, made_on.day, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            new.writestr(info, data)
    if filled != len(answers):
        raise ValueError(f"filled {filled} formula answers, expected {len(answers)}")


def write_workbook(config: Config, out: Path) -> Path:
    path = out / f"Affordability-Data-With-Sources-{config.build.flyer_year}.xlsx"
    path.parent.mkdir(parents=True, exist_ok=True)
    book, answers = build_workbook(config)
    save_workbook(book, answers, path, config.build.pdf_date)
    return path
