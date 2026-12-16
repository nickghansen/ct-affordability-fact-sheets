"""Check the build and write build/validation_report.md."""

from pathlib import Path

from ctami.config import Config
from ctami.transform.tidy import LONG_CSV
from ctami.transform.towns import TOWNS_CSV, read_towns
from ctami.validate.metrics import flagged_values, limit_differences, metric_failures
from ctami.validate.sources import constant_failures, table_failures
from ctami.validate.towns import town_failures


def hard_failures(config: Config) -> list[str]:
    """List every problem that must stop a build, in a fixed order."""
    failures = [
        f"Constant `{name}`: `{field}` is UNVERIFIED"
        for name, constant in sorted(config.constants.items())
        for field in constant.unverified_fields
    ]
    failures += constant_failures(config.constants)
    crosswalk = town_failures(TOWNS_CSV)
    failures += crosswalk
    if not crosswalk:
        failures += metric_failures(LONG_CSV, read_towns(), config.metrics)
        if LONG_CSV.exists():
            failures += table_failures(config)
    return failures


def warnings() -> list[str]:
    """Things a person should know that do not stop the build."""
    if not TOWNS_CSV.exists():
        return []
    return limit_differences(LONG_CSV, read_towns()) + flagged_values(LONG_CSV)


def write_report(config: Config, path: Path) -> bool:
    """Write the report. Returns True only if there are no hard failures."""
    failures = hard_failures(config)
    lines = ["# Validation report", "", f"Result: {'FAIL' if failures else 'PASS'}", ""]
    lines += ["## Hard failures", ""]
    lines += [f"- {failure}" for failure in failures] or ["None."]
    lines += ["", "## Warnings", ""]
    lines += [f"- {warning}" for warning in warnings()] or ["None."]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return not failures
