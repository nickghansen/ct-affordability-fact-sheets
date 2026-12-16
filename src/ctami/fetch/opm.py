"""Connecticut OPM real estate sales, through data.ct.gov's Socrata API."""

from urllib.parse import quote

import httpx

from ctami.config import Source
from ctami.snapshots import save_snapshot

PAGE = 50000
WHERE = "listyear >= 2016"
COLUMNS = (
    "serialnumber,listyear,daterecorded,town,assessedvalue,saleamount,"
    "propertytype,residentialtype,nonusecode"
)


def fetch(source: Source):
    """Download every page, plus the row count the pages must add up to."""
    count_url = f"{source.url}.json?$select=count(*)&$where={quote(WHERE)}"
    with httpx.Client(timeout=300, transport=httpx.HTTPTransport(retries=3)) as client:
        total = int(client.get(count_url).raise_for_status().json()[0]["count"])
        urls = {"count.json": count_url}
        for page, offset in enumerate(range(0, total, PAGE), start=1):
            urls[f"sales_{page:03}.csv"] = (
                f"{source.url}.csv?$select={COLUMNS}&$where={quote(WHERE)}"
                f"&$order=:id&$limit={PAGE}&$offset={offset}"
            )
        return save_snapshot(source, urls, client)
