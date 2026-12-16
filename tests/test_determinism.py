"""The toolchain must give byte-identical PDFs. Phase 4 adds the full double build."""

import hashlib
import time
from datetime import date

from ctami.config import ROOT
from ctami.render.typst import compile_pdf

TEMPLATE = ROOT / "tests" / "fixtures" / "smoke.typ"


def build(path, pdf_date=date(2026, 1, 1), town="Branford"):
    compile_pdf(TEMPLATE, path, pdf_date, {"town": town})
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_same_input_gives_identical_bytes(tmp_path, monkeypatch):
    first = build(tmp_path / "a.pdf")
    time.sleep(1.1)  # PDF dates have one-second precision, so let the clock move on
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    second = build(tmp_path / "subfolder" / "b.pdf")
    assert first == second


def test_hash_changes_when_content_or_date_changes(tmp_path):
    original = build(tmp_path / "a.pdf")
    assert build(tmp_path / "b.pdf", town="Hamden") != original
    assert build(tmp_path / "c.pdf", pdf_date=date(2026, 1, 2)) != original
