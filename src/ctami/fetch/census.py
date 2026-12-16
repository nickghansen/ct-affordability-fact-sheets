"""Census Bureau reference files used for the town crosswalk."""

import httpx

from ctami.config import Source
from ctami.snapshots import save_snapshot

# source id -> file name inside its snapshot
FILES = {
    "census_ct_crosswalk": "crosswalk.txt",
    "census_cousub_2020": "cousub2020.txt",
    "census_gazetteer_cousub": "gazetteer.txt",
    "omb_cbsa_delineation": "delineation.xlsx",
}


def fetch(source: Source):
    """Download the file at the source's registered URL into a new snapshot."""
    with httpx.Client(follow_redirects=True, timeout=60) as client:
        return save_snapshot(source, {FILES[source.id]: source.url}, client)
