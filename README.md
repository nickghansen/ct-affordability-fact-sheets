# Connecticut town affordability fact sheets

Builds a two-page "Income & Affordability Breakdown" PDF for Connecticut towns from
public data. The same inputs always produce identical files. Data is built and checked for all 169 towns; flyers are currently made
for the 15 towns of the South Central Regional Council of Governments (`flyer_towns` in
`config/build.yaml`).

## Check one number, no software needed

The quickest way is `build/Affordability-Data-With-Sources-2026.xlsx`. Every number has a
link beside it to the official page, and a note on where to look. Or, starting from a flyer:

1. Note the small footnote number beside the figure, and read that source at the bottom
   of the page.
2. Open `build/pdf/Methodology.pdf`. "Formulas" says how the figure is worked out.
   "Statewide figures" gives the exact words to look for on each official page, with a
   permanent saved copy of the page where there is one.
3. `data/processed/town_metrics.csv` has every figure, one per row, with its source,
   data year, margin of error and any flags. Open it in any spreadsheet program.
4. `data/raw/<source>/` holds the file exactly as downloaded. Its `manifest.json` gives
   the web address, time and SHA-256 checksum.

Example: Branford's $1,744 a month is HUD's 1-person low-income limit x 0.30 / 12. The
limit, $69,750, is `il80_p1` in
`data/raw/hud_income_limits/FY2026/<date>/0917007310.json`; 0917007310 is Branford's code
in `data/reference/towns.csv`.

## Rebuild everything from scratch

Needs a Mac or Linux (x86-64) computer with `make`, `curl` and an internet connection for
setup. No API keys are needed, because the downloaded data is included.

```
make setup         # installs pinned, checksummed tools inside this folder only
make clean-build
make all           # rebuild all tables, validate them, make the PDFs
make test
```

Then compare `build/SHA256SUMS` with the copy published alongside the flyers. On the same
kind of computer they should match exactly. They have not been compared between Mac and
Linux.

## Commands

| Command | What it does |
| --- | --- |
| `make all` | transform, validate, render. Does not download anything |
| `make transform` | Pinned raw files -> `data/processed/` and `data/reference/towns.csv` |
| `make validate` | Checks all 169 towns; writes `build/validation_report.md` |
| `make render` | Flyers, methodology, linked workbook and CSV; refuses if validation fails |
| `make render TOWN="New London"` | One flyer, for any of the 169 towns |
| `make fetch SOURCE=<id>` | Download a new snapshot. Never overwrites an old one |
| `make test` | All tests, including building everything twice and comparing |
| `make clean-build` | Deletes `build/` only |

## Updating the data

1. For HUD and Census, copy `.env.example` to `.env` and add free API keys.
2. `make fetch SOURCE=<id>`, then put the line it prints into `config/build.yaml`.
3. Files downloaded by hand are covered in `data/manual/README.md`. Statewide figures are
   in `config/constants_2026.yaml`.
4. `make all`, then read `build/validation_report.md`.

## Where decisions live

- `config/build.yaml`: towns, sales filters, Census reliability limits, ladder method,
  branding
- `config/metrics.yaml`: every formula in plain English, with its code function
- `config/sources.yaml`: every source and its footnote text
- `src/ctami/render/wording.py`: every rule that changes a sentence
