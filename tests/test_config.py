import pytest
from pydantic import ValidationError

from ctami.config import Constant, Occupation, load_config
from ctami.validate import hard_failures, write_report


def constant(**changes):
    first = next(iter(load_config().constants.values()))
    return Constant.model_validate(first.model_dump() | changes)


def test_committed_config_is_well_formed():
    load_config()


def test_unknown_fields_are_errors():
    with pytest.raises(ValidationError):
        Occupation.model_validate({"soc_code": "00-0000", "label": "x", "typo": 1})


@pytest.mark.parametrize("field", ["confirmed_by", "effective_date"])
def test_unverified_field_fails_validation(tmp_path, field):
    config = load_config().model_copy(
        update={"constants": {"wage": constant(**{field: "UNVERIFIED"})}}
    )
    assert f"Constant `wage`: `{field}` is UNVERIFIED" in hard_failures(config)
    report = tmp_path / "report.md"
    assert write_report(config, report) is False
    assert "Result: FAIL" in report.read_text(encoding="utf-8")


@pytest.mark.parametrize("change", [{"quote": ""}, {"citation_url": "ssa.gov"}, {"archived_url": ""}, {"confirmed_by": ""}])
def test_a_constant_must_say_exactly_where_it_came_from(change):
    with pytest.raises(ValidationError):
        constant(**change)


def test_each_constant_is_its_own_entry():
    """Guards against one value being copied into the others by a YAML shortcut."""
    values = [c.published_value for c in load_config().constants.values()]
    assert len(values) == len(set(values))
