"""HUD USER API: Fair Market Rents and income limits."""

import time

import httpx

from ctami.config import Source
from ctami.fetch.secrets import read_secret
from ctami.snapshots import save_snapshot
from ctami.transform.towns import TOWNS_CSV, read_towns

SECONDS_BETWEEN_REQUESTS = 1.1  # stay polite: under 60 requests a minute


def fetch(source: Source):
    """Download one statewide file, or one income limit file per town."""
    if source.id in ("hud_fmr", "hud_income_limits_state"):
        urls = {"statedata.json": source.url}
    else:
        geoids = [town["new_geoid"] for town in read_towns(TOWNS_CSV)]
        urls = {f"{g}.json": source.url.replace("{entityid}", g) for g in geoids}
    with httpx.Client(
        headers={"Authorization": f"Bearer {read_secret('HUD_API_TOKEN')}"},
        timeout=60,
        transport=httpx.HTTPTransport(retries=3),
        event_hooks={"request": [lambda request: time.sleep(SECONDS_BETWEEN_REQUESTS)]},
    ) as client:
        return save_snapshot(source, urls, client)
