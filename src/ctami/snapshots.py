"""Immutable raw snapshots.

Layout: data/raw/<source_id>/<vintage>/<UTC time>/ holding the downloaded files
and manifest.json. A snapshot is never changed; fetching again adds a new one.
"""

import hashlib
import json
import tempfile
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

import httpx

from ctami.config import ROOT, Build, Source

RAW = ROOT / "data" / "raw"


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def save_snapshot(
    source: Source,
    urls: Mapping[str, str],
    client: httpx.Client,
    raw_dir: Path = RAW,
    now: datetime | None = None,
    bodies: Mapping[str, dict] | None = None,
) -> Path:
    """Download {file name: URL} into a new snapshot folder and return it.

    A file named in `bodies` is requested by POST with that JSON body.
    Nothing is kept unless every download returns status 200 with a body.
    Request headers are never recorded, nor client-wide parameters, so
    a token or key cannot reach the manifest.
    """
    now = now or datetime.now(UTC)
    parent = raw_dir / source.id / source.vintage
    target = parent / now.strftime("%Y-%m-%dT%H%M%SZ")
    if target.exists():
        raise FileExistsError(f"{target} exists; snapshots are never overwritten")
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as work:
        folder = Path(work) / "snapshot"
        folder.mkdir()
        files = []
        for name, url in sorted(urls.items()):
            body = (bodies or {}).get(name)
            response = client.post(url, json=body) if body else client.get(url)
            if response.status_code != 200 or not response.content:
                raise RuntimeError(
                    f"{source.id}: {url} returned status {response.status_code}, "
                    f"{len(response.content)} bytes"
                )
            (folder / name).write_bytes(response.content)
            files.append({
                **({"request_body": body} if body else {}),
                "name": name,
                "url": url,
                "retrieved_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "http_status": response.status_code,
                "sha256": sha256(response.content),
            })
        manifest = {"source_id": source.id, "vintage": source.vintage, "files": files}
        (folder / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        folder.rename(target)
    return target


def read_pinned(build: Build, source_id: str, name: str, raw_dir: Path = RAW) -> bytes:
    """Read one file from the snapshot pinned in build.yaml, checking its SHA-256."""
    if source_id not in build.snapshots:
        raise RuntimeError(f"no snapshot pinned for {source_id} in config/build.yaml")
    folder = raw_dir / source_id / build.snapshots[source_id]
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    expected = {entry["name"]: entry["sha256"] for entry in manifest["files"]}[name]
    content = (folder / name).read_bytes()
    if sha256(content) != expected:
        raise RuntimeError(f"{folder / name} does not match its manifest checksum")
    return content


def manifest_names(build: Build, source_id: str, raw_dir: Path = RAW) -> list[str]:
    """Names of the files in the pinned snapshot, sorted."""
    folder = raw_dir / source_id / build.snapshots[source_id]
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    return sorted(entry["name"] for entry in manifest["files"])
