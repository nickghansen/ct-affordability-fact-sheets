"""Run every transform."""

from ctami.config import Config
from ctami.transform.acs import acs_rows
from ctami.transform.alice import alice_rows
from ctami.transform.hud import hud_rows
from ctami.transform.oews import wage_rows
from ctami.transform.opm import sale_rows
from ctami.transform.tidy import Row


def all_rows(config: Config, towns: list[dict]) -> list[Row]:
    """Every metric for every town."""
    sources = {source.id: source for source in config.sources}
    return [
        *hud_rows(config.build, sources, towns),
        *sale_rows(config.build, sources["ct_opm_sales"], towns),
        *acs_rows(config.build, sources["census_acs5"], towns),
        *alice_rows(sources["united_way_alice"], towns),
        *wage_rows(config, sources["bls_oews_wages"], towns),
    ]
