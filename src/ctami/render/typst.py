"""Run the pinned Typst binary so the same input always gives the same PDF."""

import os
import platform
import subprocess
from datetime import UTC, date, datetime
from pathlib import Path

from ctami.config import ROOT


def pinned_typst(root: Path = ROOT) -> Path:
    """Path of the Typst binary that tools.lock pins for this machine."""
    this_platform = f"{platform.system()}-{platform.machine()}"
    for line in (root / "tools.lock").read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) == 5 and fields[0] == "typst" and fields[2] == this_platform:
            binary = root / ".tools" / f"typst-{fields[1]}" / "typst"
            if not binary.exists():
                raise FileNotFoundError(f"{binary} is missing: run `make setup`")
            return binary
    raise RuntimeError(f"tools.lock pins no Typst for {this_platform}")


def compile_pdf(template: Path, output: Path, pdf_date: date, inputs: dict[str, str]) -> None:
    """Compile a template, dating the PDF pdf_date (midnight UTC), not today.

    Only the fonts in templates/fonts are available, so a missing font cannot be silently replaced by
    whatever this computer has installed. Typst warnings are treated as errors.
    """
    epoch = int(datetime(pdf_date.year, pdf_date.month, pdf_date.day, tzinfo=UTC).timestamp())
    command = [
        str(pinned_typst()), "compile",
        "--root", str(ROOT),
        "--ignore-system-fonts",
        "--ignore-embedded-fonts",
        "--font-path", str(ROOT / "templates" / "fonts"),
        "--creation-timestamp", str(epoch),
    ]
    for key, value in sorted(inputs.items()):
        command += ["--input", f"{key}={value}"]
    command += [str(template), str(output)]
    # Drop TYPST_* variables so a user's own settings cannot change the output.
    env = {k: v for k, v in os.environ.items() if not k.startswith("TYPST_")}
    output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(command, capture_output=True, text=True, env=env)
    if result.returncode != 0 or result.stderr.strip():
        output.unlink(missing_ok=True)
        raise RuntimeError(f"Typst failed for {template}:\n{result.stderr}")
