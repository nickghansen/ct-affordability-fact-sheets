"""Census ACS 5-year housing cost tables for every Connecticut town."""

import httpx

from ctami.config import Source
from ctami.fetch.secrets import read_secret
from ctami.snapshots import save_snapshot


def fetch(source: Source):
    """Download both tables. The key is a client parameter, so it is never recorded."""
    where = "for=county%20subdivision:*&in=state:09"
    urls = {
        f"{table}.json": f"{source.url}?get=NAME,group({table})&{where}"
        for table in ("B25070", "B25091")
    }
    with httpx.Client(timeout=120) as client:
        key = read_secret("CENSUS_API_KEY")
        client.event_hooks["request"] = [lambda r: setattr(r, "url", r.url.copy_add_param("key", key))]
        return save_snapshot(source, urls, client)
