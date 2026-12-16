import pytest

from ctami.config import load_config
from ctami.transform.towns import TOWNS_CSV, build_towns, require_equal, write_towns
from ctami.validate.towns import town_failures


@pytest.fixture(scope="module")
def towns():
    return build_towns(load_config().build)


def test_shape(towns):
    assert len(towns) == 169
    assert len({t["planning_region"] for t in towns}) == 9
    assert len({t["legacy_county"] for t in towns}) == 8
    # The town part of the code (last five digits) did not change in 2022.
    assert all(t["old_geoid"][-5:] == t["new_geoid"][-5:] for t in towns)


def test_committed_file_matches_a_fresh_build(towns, tmp_path):
    write_towns(towns, tmp_path / "towns.csv")
    assert (tmp_path / "towns.csv").read_bytes() == TOWNS_CSV.read_bytes()


def test_disagreeing_sources_stop_the_build():
    with pytest.raises(ValueError, match="Branford"):
        require_equal("a and b", {"1": "Branford"}, {"1": "Hamden"})


def test_validation_catches_missing_duplicate_and_blank(towns, tmp_path):
    path = tmp_path / "towns.csv"
    filled = towns
    write_towns(filled, path)
    assert town_failures(path) == []
    write_towns(filled[1:], path)
    assert any("168 rows" in f for f in town_failures(path))
    write_towns([filled[1], *filled[1:]], path)
    assert any("duplicate" in f for f in town_failures(path))
    write_towns([filled[0] | {"hud_area_code": ""}, *filled[1:]], path)
    assert town_failures(path) == ["towns.csv: `hud_area_code` is blank for 1 towns"]
