"""Command line: python -m ctami {fetch,transform,validate,render}."""

import argparse
import sys

from ctami.config import ROOT, Config, load_config
from ctami.fetch import acs, census, hud, oews, opm
from ctami.render.factsheet import render
from ctami.render.outputs import write_checksums, write_methodology, write_spreadsheet
from ctami.render.workbook import write_workbook
from ctami.transform.build import all_rows
from ctami.transform.statewide import statewide_values, write_statewide
from ctami.transform.tidy import LONG_CSV, write_tables
from ctami.transform.towns import TOWNS_CSV, build_towns, write_towns
from ctami.validate import write_report

FETCHERS = {
    "hud_fmr": hud.fetch,
    "hud_income_limits": hud.fetch,
    "hud_income_limits_state": hud.fetch,
    "census_acs5": acs.fetch,
    "ct_opm_sales": opm.fetch,
    "bls_oews_wages": oews.fetch,
}


def fetch(config: Config, wanted: list[str]) -> None:
    """Snapshot the named sources, or every source that can be fetched by script."""
    sources = {s.id: s for s in config.sources if s.access != "manual"}
    for source_id in wanted or sorted(sources):
        if source_id not in sources:
            raise SystemExit(f"{source_id} is not a fetchable source in config/sources.yaml")
        source = sources[source_id]
        folder = FETCHERS.get(source_id, census.fetch)(source)
        print(f"To use it, set in config/build.yaml:  {source_id}: {source.vintage}/{folder.name}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="ctami")
    parser.add_argument("stage", choices=["fetch", "transform", "validate", "render"])
    parser.add_argument("source", nargs="*", help="for fetch: source ids; for render: town names")
    args = parser.parse_args()
    stage = args.stage
    config = load_config()
    if stage == "fetch":
        fetch(config, args.source)
        return 0
    if stage == "transform":
        towns = build_towns(config.build)
        write_towns(towns)
        print(f"Wrote {len(towns)} towns to {TOWNS_CSV.relative_to(ROOT)}")
        rows = all_rows(config, towns)
        write_tables(rows, config.metrics)
        write_statewide(statewide_values(config))
        print(f"Wrote {len(rows)} values to {LONG_CSV.relative_to(ROOT)}")
        return 0
    if stage == "validate":
        report = ROOT / "build" / "validation_report.md"
        passed = write_report(config, report)
        print(f"{'PASS' if passed else 'FAIL'}: see {report.relative_to(ROOT)}")
        return 0 if passed else 1
    out = ROOT / "build"
    paths = render(config, args.source or config.build.flyer_towns, out)
    if not args.source:
        paths += [write_methodology(config, out), write_spreadsheet(config, out)]
        paths.append(write_workbook(config, out))
        paths.append(write_checksums(paths, out))
    for path in paths:
        print(f"Wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
