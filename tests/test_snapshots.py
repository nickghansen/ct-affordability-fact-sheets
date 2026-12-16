import json
from datetime import UTC, datetime

import httpx
import pytest

from ctami.config import load_config
from ctami.snapshots import read_pinned, save_snapshot

NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
SOURCE = load_config().sources[0]
URLS = {"data.txt": "https://example.test/data"}


def client(status=200, body=b"hello", **kwargs):
    reply = httpx.MockTransport(lambda request: httpx.Response(status, content=body))
    return httpx.Client(transport=reply, **kwargs)


def pinned(folder):
    build = load_config().build
    return build.model_copy(update={"snapshots": {SOURCE.id: f"{SOURCE.vintage}/{folder.name}"}})


def test_snapshot_round_trip(tmp_path):
    folder = save_snapshot(SOURCE, URLS, client(), tmp_path, NOW)
    assert folder.name == "2026-01-02T030405Z"
    entry = json.loads((folder / "manifest.json").read_text())["files"][0]
    assert entry["url"] == URLS["data.txt"] and entry["http_status"] == 200
    assert read_pinned(pinned(folder), SOURCE.id, "data.txt", tmp_path) == b"hello"


def test_never_overwrites(tmp_path):
    folder = save_snapshot(SOURCE, URLS, client(), tmp_path, NOW)
    with pytest.raises(FileExistsError):
        save_snapshot(SOURCE, URLS, client(body=b"new"), tmp_path, NOW)
    assert (folder / "data.txt").read_bytes() == b"hello"


@pytest.mark.parametrize("status, body", [(404, b"no"), (202, b""), (200, b"")])
def test_failed_download_leaves_nothing_behind(tmp_path, status, body):
    with pytest.raises(RuntimeError):
        save_snapshot(SOURCE, URLS, client(status, body), tmp_path, NOW)
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_changed_file_is_refused(tmp_path):
    folder = save_snapshot(SOURCE, URLS, client(), tmp_path, NOW)
    (folder / "data.txt").write_bytes(b"tampered")
    with pytest.raises(RuntimeError, match="checksum"):
        read_pinned(pinned(folder), SOURCE.id, "data.txt", tmp_path)


def test_token_is_never_saved(tmp_path):
    secret = client(headers={"Authorization": "Bearer SECRET"})
    folder = save_snapshot(SOURCE, URLS, secret, tmp_path, NOW)
    assert all(b"SECRET" not in path.read_bytes() for path in folder.iterdir())
