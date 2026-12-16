"""Flyer wording, footnotes, layout math and identical rebuilds."""

import hashlib
import json
import tempfile
from decimal import Decimal
from pathlib import Path

import pytest

from ctami.config import ROOT, load_config
from ctami.render import factsheet, outputs, wording, workbook
from ctami.transform.towns import read_towns

CONFIG = load_config()
TOWNS = read_towns()
VALUES, FLAGS = factsheet.read_values()


def data_for(name):
    town = next(t for t in TOWNS if t["town"] == name)
    return factsheet.build_data(CONFIG, town, TOWNS, VALUES, FLAGS)


def pieces(node):
    """Every text piece anywhere in the flyer data."""
    if isinstance(node, dict):
        if "kind" in node:
            yield node
        for value in node.values():
            yield from pieces(value)
    elif isinstance(node, list):
        for value in node:
            yield from pieces(value)


def text_of(node):
    return "".join(p["text"] for p in pieces(node) if p["kind"] != "note")


def test_possessive():
    assert wording.possessive("Branford") == "Branford’s"
    assert wording.possessive("Windsor Locks") == "Windsor Locks’"


def test_whole_percent_rounds_half_up():
    assert wording.whole_percent(Decimal("50.5")) == "51%"
    assert wording.whole_percent(Decimal("50.4")) == "50%"


@pytest.mark.parametrize(
    "change, headline, fact",
    [
        ("51.8", "has risen from $1 in 2018 to $2 in 2024", "increased approximately 52%"),
        ("-8.5", "has fallen from $1 in 2018 to $2 in 2024", "decreased approximately 9%"),
        ("0.0", "was about the same in 2024 ($2) as in 2018 ($1)", "changed by less than 1%"),
        ("0.4", "has risen from", "changed by less than 1%"),
    ],
)
def test_price_wording(change, headline, fact):
    assert headline in wording.price_headline("X", "$1", 2018, "$2", 2024, Decimal(change))
    assert fact in wording.price_fact(2018, 2024, Decimal(change))


def test_printed_price_change_matches_the_printed_prices():
    """A reader with a calculator must get the percent on the flyer."""
    checked = 0
    for town in (t["town"] for t in TOWNS):
        base, latest = VALUES[town]["sale_price_base"], VALUES[town]["sale_price_latest"]
        if base and latest:
            exact = (Decimal(latest) / Decimal(base) - 1) * 100
            stored = VALUES[town]["sale_price_change"]
            assert wording.whole_percent(stored) == wording.whole_percent(exact), town
            checked += 1
    assert checked > 120


def test_sale_years_wording():
    usual = wording.sale_years_note("X", 2019, 2024, (2019, 2024))
    assert "2019 is October 2018 through September 2019" in usual and "incomplete" not in usual
    other = wording.sale_years_note("X", 2020, 2025, (2019, 2024))
    assert "Most towns compare 2019 and 2024" in other and "incomplete" in other


def test_only_bethany_and_madison_use_the_later_years():
    later = [t for t in CONFIG.build.flyer_towns if VALUES[t]["sale_year_base"] == 2020]
    assert later == ["Bethany", "Madison"]


def test_area_names():
    assert wording.area_name("New Haven, CT MSA") == "the New Haven, CT metropolitan area"
    expected = "the Northwest Hills Planning Region"
    assert wording.area_name("Northwest Hills Planning Region, CT") == expected


def test_spread_keeps_order_and_spacing():
    gap = Decimal(10)
    result = factsheet.spread([Decimal(n) for n in (0, 50, 52, 53, 100)], gap)
    assert all(b - a >= gap for a, b in zip(result, result[1:]))
    assert result[0] == 0 and result[-1] == 100  # labels with room do not move


@pytest.mark.parametrize("name", [t["town"] for t in TOWNS])
def test_every_footnote_resolves_on_its_own_page(name):
    data = data_for(name)
    for page in (data["page1"], data["page2"]):
        used = {m for p in pieces(page) if p["kind"] == "note" for m in p["text"].split(",")}
        listed = {note["marker"] for note in page["notes"]}
        assert used == listed


def test_area_list_is_the_towns_own_area():
    text = text_of(data_for("Branford")["page1"]["area"])
    assert "New Haven, CT metropolitan area" in text
    listed = text.split("also includes: ")[1].rstrip(".").split(", ")
    assert "Hamden" in listed and "Hartford" not in listed and "Branford" not in listed
    assert listed == sorted(listed) and len(listed) == 14


def test_areas_with_mixed_limits_say_so():
    assert "not the same for every town" in text_of(data_for("Norwalk")["page1"]["area"])
    assert "not the same for every town" not in text_of(data_for("Branford")["page1"]["area"])


def test_suppressed_price_is_not_printed():
    text = text_of(data_for("Union")["page1"])
    assert "Too few sales are on record in Union" in text
    assert "increased" not in text and "None" not in text


def test_fonts_match_their_checksums():
    folder = ROOT / "templates" / "fonts"
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ")
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest


def test_flyer_towns_are_the_south_central_region():
    region = {t["town"] for t in TOWNS if t["planning_region"].startswith("South Central")}
    assert set(CONFIG.build.flyer_towns) == region and len(region) == 15


def test_unreliable_renter_figure_is_explained_not_printed():
    text = text_of(data_for("Bethany")["page1"]["burdens"])
    assert "renter" not in text and "homeowner households are cost burdened" in text
    notes = " ".join(n["text"] for n in data_for("Bethany")["page1"]["notes"])
    assert "sample of renter households in Bethany is too small" in notes


def test_two_full_builds_are_identical():
    def build():
        # Inside the project, because Typst may only read files under it.
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as folder:
            out = Path(folder)
            factsheet.render(CONFIG, CONFIG.build.flyer_towns, out)
            outputs.write_methodology(CONFIG, out)
            outputs.write_spreadsheet(CONFIG, out)
            workbook.write_workbook(CONFIG, out)
            return {
                str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(out.rglob("*")) if p.is_file()
            }

    first = build()
    assert len(first) == 2 * 16 + 2  # 15 towns and the methodology as JSON and PDF, plus CSV and Excel
    assert first == build()


def test_nothing_names_an_organization_until_one_adopts_the_flyers():
    branding = CONFIG.build.branding
    assert not any((branding.org_name, branding.copyright_line, branding.call_to_action))
    printed = json.dumps([data_for("Branford"), outputs.methodology_data(CONFIG)])
    assert "Housing Collective" not in printed and "No AI" not in printed


def test_workbook_has_a_link_for_every_number():
    book, answers = workbook.build_workbook(CONFIG)
    for title, figure, link in (("Town numbers", 2, 4), ("Shared numbers", 1, 4)):
        for row in book[title].iter_rows(min_row=2):
            name = row[figure - 1].value
            if not name.startswith(("Assumption", "Change in sale price")):
                assert row[link - 1].hyperlink, (title, name)
    assert len(answers) > 200


def test_workbook_matches_the_flyer_data():
    book, answers = workbook.build_workbook(CONFIG)
    sheet = book["At a glance"]
    assert [c.value for c in sheet["A"][1:]] == sorted(CONFIG.build.flyer_towns)
    for row in range(2, sheet.max_row + 1):
        v = VALUES[sheet.cell(row, 1).value]
        assert answers["At a glance", f"C{row}"] == v["sale_price_base"]
        assert answers["At a glance", f"G{row}"] == v["owners_cost_burdened"] / 100


def test_sales_links_cover_october_through_september():
    link = workbook.sales_links("Branford", 2024, CONFIG.build.sales)[0]
    assert "2023-10-01" in link and "2024-09-30" in link
