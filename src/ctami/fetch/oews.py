"""BLS OEWS annual median wages, through the public BLS API."""

import httpx

from ctami.config import Source, load_config
from ctami.snapshots import save_snapshot
from ctami.transform.oews import series_id
from ctami.transform.towns import read_towns

SERIES_PER_REQUEST = 25  # limit without a registration key


def fetch(source: Source):
    """Request every occupation in every Connecticut OEWS area."""
    areas = sorted({town["oews_area_code"] for town in read_towns()})
    codes = [occupation.soc_code for occupation in load_config().occupations]
    ids = [series_id(area, code) for area in areas for code in codes]
    year = source.vintage[:4]
    bodies = {
        f"wages_{i // SERIES_PER_REQUEST + 1:02}.json": {
            "seriesid": ids[i : i + SERIES_PER_REQUEST], "startyear": year, "endyear": year,
        }
        for i in range(0, len(ids), SERIES_PER_REQUEST)
    }
    with httpx.Client(timeout=60) as client:
        return save_snapshot(source, dict.fromkeys(bodies, source.url), client, bodies=bodies)
