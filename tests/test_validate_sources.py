"""Validation must catch data that no longer matches its source."""

from decimal import Decimal

import pytest

from ctami.config import load_config
from ctami.render import factsheet, outputs, workbook
from ctami.transform.tidy import LONG_CSV
from ctami.transform.towns import TOWNS_CSV, read_manual, read_towns
from ctami.validate.sources import constant_failures, table_failures

CONFIG = load_config()


@pytest.mark.parametrize(
    "name, wrong",
    [
        ("federal_poverty_guideline_1_person", "18960"),
        ("ct_minimum_wage", "16.49"),
        ("max_ssi_benefit", "967"),  # last year's amount, which is also in the quote
        ("max_social_security_benefit", "5181"),
    ],
)
def test_mistyped_constant_is_caught(name, wrong):
    assert constant_failures(CONFIG.constants) == []
    changed = CONFIG.constants[name].model_copy(update={"published_value": Decimal(wrong)})
    assert constant_failures(CONFIG.constants | {name: changed})


def edited(path, folder, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    copy = folder / path.name
    copy.write_text(text.replace(old, new), encoding="utf-8", newline="")
    return copy


def test_town_in_the_wrong_hud_area_is_caught(tmp_path):
    lines = TOWNS_CSV.read_text(encoding="utf-8").splitlines()
    hartford = next(line for line in lines if line.startswith("Hartford,"))
    wrong = hartford.replace("METRO25540M25540", "METRO35300M35300", 1)
    copy = edited(TOWNS_CSV, tmp_path, hartford, wrong)
    failures = table_failures(CONFIG, towns_csv=copy)
    assert len(failures) == 1 and "Hartford" in failures[0]


def test_wrong_source_label_is_caught(tmp_path):
    copy = edited(LONG_CSV, tmp_path, ",hud_fmr,", ",made_up_source,")
    assert "does not match the raw files" in table_failures(CONFIG, long_csv=copy)[0]


def test_wording_follows_the_ladder_method():
    ladder = CONFIG.build.ladder.model_copy(update={"method": "four_person_median_x_factor"})
    config = CONFIG.model_copy(
        update={"build": CONFIG.build.model_copy(update={"ladder": ladder})}
    )
    values, flags = factsheet.read_values()
    towns = read_towns()
    town = next(t for t in towns if t["town"] == "Branford")
    for settings, expected, other in (
        (CONFIG, "twice HUD’s published", "70% of HUD’s"),
        (config, "70% of HUD’s published 4-person median", "($87,200) is twice"),
    ):
        data = factsheet.build_data(settings, town, towns, values, flags)
        explainer = "".join(p["text"] for p in data["page2"]["explainer"])
        assert expected in explainer and other not in explainer
        notes = " ".join(n["text"] for n in data["page1"]["notes"])
        assert expected in notes and other not in notes
        assert expected.lower() in str(outputs.methodology_data(settings)["metrics"]).lower()
    sheet = workbook.build_workbook(config)[0]["Shared numbers"]
    assert "70% of HUD’s" in [r[6].value for r in sheet.iter_rows() if r[0].value == "Area Median Income, 1 person"][0]


def test_rent_names_its_year():
    values, flags = factsheet.read_values()
    towns = read_towns()
    data = factsheet.build_data(CONFIG, towns[0], towns, values, flags)
    assert "HUD’s 2026 Fair Market Rent" in str(data["page1"]["facts"])


def test_flyer_towns_share_figures_only_because_they_share_areas():
    """Includes Milford, which HUD moved into the New Haven area in FY 2026."""
    by_name = {t["town"]: t for t in read_towns()}
    towns = [by_name[name] for name in CONFIG.build.flyer_towns]
    assert by_name["Milford"]["hud_area_name"] == "New Haven, CT MSA"
    assert by_name["Milford"]["hud_rent_area_name"] == "New Haven, CT MSA"
    workbook.require_same_areas(towns)
    # Ansonia has the same 1-person 80% limit ($69,750) but is in another area.
    with pytest.raises(ValueError, match="not all in one area"):
        workbook.require_same_areas([*towns, by_name["Ansonia"]])


def test_missing_manual_file_says_where_to_get_it(tmp_path):
    """The ALICE spreadsheet is not in the repository, so a fresh copy starts without it."""
    (tmp_path / "SHA256SUMS").write_text("0  some.xlsx\n", encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="README.md says where to get it"):
        read_manual("some.xlsx", tmp_path)
