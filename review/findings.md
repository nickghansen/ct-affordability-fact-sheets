# Independent review findings

Reviewed commit `5b0e7bb` on 2026-12-15. Only files in `review/` were written. Tests, rebuilds
and deliberate breakages were run on a copy outside the repo.

## Summary

- **The arithmetic is right.** I recomputed 380 values for five towns from the raw files and
  found 0 mismatches with `town_metrics.csv`. The same script found 0 mismatches in all
  12,844 values for 169 towns.
- **The main problem is the sale price comparison.** On 8 of the 15 flyers it compares periods
  that are not alike. Seven disclose this in a footnote; North Branford does not.
- **Two items need your decision before release:** permission to reuse the ALICE data, and the
  AMI ladder method, which is not the default your spec asked for.
- **Several constraints are met today but not enforced.** A wrong constant or a wrong
  source label can pass `make validate`.

## Findings, most severe first

### High

**H1. The headline price change often compares unlike periods.**
The spec asks for "the latest full year available". For many towns the state file covers only
part of 2018 or 2024. Usable sales by town:

| Town | 2018 | 2024 | Printed change | Same calendar months only |
| --- | --- | --- | --- | --- |
| Madison | Jan-Sep (210) | Oct-Dec (53) | +39% | No month in common |
| Bethany | 8 months, none after Sep (41) | Oct-Dec (17), so 2023-2025 is pooled | +50% | No month in common |
| Branford | 12 months (384) | Jan-Sep (223) | +52% | +47% |
| Wallingford | 12 months (489) | Jan-Sep (293) | +45% | +48% |
| West Haven | 12 months (491) | Jan-Sep (304) | +79% | +78% |
| Guilford | Oct-Dec (77) | 12 months (295) | +45% | +45% |
| Orange | Oct-Dec (28) | 12 months (75) | +55% | +55% |
| North Branford | 12 months (126) | Jan-Oct (124) | +44% | +44% |

The same-month column uses medians limited to months that have sales in both years. The change
is the largest text on page 1; the caveat is a small lettered note. For Branford, Wallingford
and West Haven, 2023 has sales in all 12 months, so 2023 is their latest full year.
Evidence: `sales_checks_output.txt`.

**H2. ALICE reuse permission is unresolved, and the repo contradicts itself.**
`config/sources.yaml` says the terms are "Not yet checked". The workbook's first sheet
(`src/ctami/render/workbook.py`, `write_start`) says United For ALICE requires written consent
before republishing. All 15 flyers print an ALICE figure. I did not read the terms myself.

**H3. The AMI ladder does not use the spec's default, and the switch prints false text.**
- The spec's default is the 4-person median x 0.70, which gives $86,240. `config/build.yaml`
  uses twice HUD's 50% limit, which gives $87,200. The file says "Chosen 2026-12-15" but not by
  whom. $87,200 is also the figure your spec lists as known error 3, though its origin is now
  explained.
- The reason given is sound: with the 0.70 method, the 80% rung is more than $1,000 from HUD's
  limit in 68 towns. I confirmed that count.
- I switched the method to the spec's default and rendered Branford. It printed "$86,240" and
  still said it "is computed as twice HUD's published 1-person 50% limit". The wording is fixed
  text in `src/ctami/render/factsheet.py` (`DOUBLED` and `explainer`) and in
  `config/metrics.yaml`. Validation passed. Evidence: `mutation_tests_output.txt`, test A.

### Medium

**M1. North Branford's missing months are not disclosed.**
Its 2024 sales stop in October, but `sale_summary` in `src/ctami/transform/opm.py` flags a year
only when 9 or fewer months have sales. The effect on the number is small (44.1% against 43.6%),
but the flyer implies a full year. Outside the flyer towns, Rocky Hill and Watertown have the
same gap in 2018 (no sales in two consecutive months, over 200 sales each).

**M2. Hand-entered constants can be wrong without any check failing.**
I changed the poverty guideline from 15960 to 18960 and left its quote at "$15,960". Validation
passed and all 250 tests passed (test C). Nothing compares `published_value` with `quote`, and
constants have no plausible range. The other three constants are pinned in a test.
The current values are correct: I found all four on the cited pages or their archived copies.

**M3. `make validate` does not check the HUD member-town list, which the spec requires.**
I gave Hartford the New Haven area code in `towns.csv`. Validation passed and the Branford flyer
listed Hartford, the exact error this project exists to prevent (test D). `make test` did
catch it, but `make all` does not run the tests.

**M4. Provenance is not enforced.**
- I replaced every `source_id` in `town_metrics.csv` with `made_up_source`. Validation passed
  and the flyer rendered normally (test E). Flyer footnotes come from source ids typed in
  `factsheet.py`, not from the data row. Only the comparison with a fresh build failed.
- The four constants have no raw snapshot or checksum, only links to web archives.
- The ALICE and OEWS area files have checksums but no `manifest.json`. Their dates and
  addresses are in a README.

**M5. The Fair Market Rent may be out of date.**
The flyers print $1,969 as "HUD's Fair Market Rent", with FY 2026 only in the footnote. The
project's own workbook says "HUD has since published FY 2027 rents". The flyer does not say so.
I did not check the FY 2027 figure.

**M6. Bethany's pooling note gives a misleading reason.**
It says "Fewer than 20 usable sales in 2024", which reads as a slow market. The file has no
usable Bethany sales for January to September 2024, then 17 in three months. The pooled
figure also includes 2025, which ends in September; the note does not say that.

**M7. The output is 15 towns, not 169.**
Phase 4 asks for 169 flyers and a statewide CSV. `build/` has 15 flyers, and
`ct_town_affordability_2026.csv` has 15 rows. The README discloses the 15 flyers. The processed
data does cover 169 towns. If you approved this, it is not a defect.

### Low

- **L1. The AI test has gaps.** I added `importlib.import_module("openai")` and a call to
  `api.x.ai` to the source, and all 5 AI tests passed (test B). The package allowlist is still a
  strong control, because an unreviewed package cannot be in `uv.lock`.
- **L2. The year-over-year change check is missing.** The spec wants it once a prior build
  exists. There is no code for it.
- **L3. Some Census figures are hidden rather than flagged.** The spec says to show unreliable
  values with a marker. Above a 30-point margin of error they are left out (22 towns; Bethany
  among the flyers). This is documented, explained on the flyer, and reasonable, but it is a
  change to confirm.
- **L4. Some figures have no marker of their own.** The three low-income limits, the ladder rungs
  and the shaded bands rely on a marker in nearby text.
- **L5. A few "Condo" sales are probably not homes.** Milford has one at $5,500, assessed at
  $4,550. Ten usable sales under $20,000 remain across the 15 towns in 2018 and 2024, too few to
  move a median much.
- **L6. `polars` is a pinned dependency that no code imports.**

## 1. Recomputation

**Towns:** Branford, Hamden, and Milford, East Haven and North Branford. The last three came
from `random.Random(20261215).sample(...)` over the other 13 SCRCOG towns in alphabetical order.
The seed is the review date, set before I saw any results.

**Method:** `reperform.py` imports none of the project's code and uses exact fractions. It follows
the project's documented definitions, so it tests the calculation, not whether each definition is
the best choice. ALICE and the OEWS area table were read from `data/manual/`, their only location.

**Mismatches: none.**

| Town | Price 2018 (n) | Price 2024 (n) | Change | Renters burdened | Owners burdened | ALICE |
| --- | --- | --- | --- | --- | --- | --- |
| Branford | $255,000 (384) | $387,000 (223) | 51.76% | 50.74% | 24.57% | 33.88% |
| Hamden | $200,000 (767) | $335,500 (636) | 67.75% | 50.94% | 27.88% | 37.25% |
| Milford | $290,000 (788) | $450,000 (568) | 55.17% | 51.27% | 25.83% | 29.68% |
| East Haven | $210,000 (390) | $325,000 (394) | 54.76% | 58.89% | 24.37% | 38.03% |
| North Branford | $282,000 (126) | $406,500 (124) | 44.15% | 30.72% | 31.32% | 30.69% |

All five share one HUD area and one wage area: 4-person median $123,200, 1-person 80% limit
$69,750, 2-bedroom rent $1,969, housing wage $37.87. All household sizes, ladder rungs, hourly
figures, ten wages and margins of error also match.

I also checked every dollar and percent figure in the data behind these five flyers (66 each).
All trace to a recomputed value, a constant or fixed wording (`flyer_text_check_output.txt`).

## 2. Hard constraints

| Constraint | Holds today? | Enforced by a test? |
| --- | --- | --- |
| No AI at run time | Yes. I read the fetch, transform, validate and render code and found none | **Mostly.** Packages and normal imports are; dynamic imports and unlisted hosts are not (L1) |
| Deterministic output | Yes. My rebuild from raw matched every hash in `build/SHA256SUMS` | **Yes, on one machine.** One test renders everything twice; others compare the town tables with a fresh build. Mac against Linux is untested, as the README says |
| Full provenance | Mostly. Constants have no raw snapshot (M4) | **Partly.** Footnotes must resolve on their page, but nothing checks that the source is the right one |
| No invented values | Yes, for everything I checked | **Partly.** `UNVERIFIED` fields, failed downloads and missing values are caught. A mistyped constant is not (M2) |
| Immutable raw data | Yes. All 191 raw files match their manifests | **Partly.** Overwriting through the fetcher and editing a file alone are caught. Editing a file and its manifest together passes `make validate`; tests caught my Branford edit because they hard-code some Branford values and expect all flyer towns to share HUD figures (test F). I did not try a town outside the flyers |

All 250 existing tests pass.

## 3. Traps

**Town codes: no issues found.** All 169 old and new codes match the Census crosswalk, and every
town's code changed. HUD and Census replies each name the expected town. The project also
cross-checks against two other Census files.

**HUD published against computed limits: no issues found in the thresholds.** The 30/50/80%
limits, the page 2 bands and the $1,744 rent all use HUD's published numbers. The computed
ladder is labelled, and rungs that equal a HUD limit are marked. See H3 for the method.

**Non-arms-length filter: works as documented.** Every sale with a non-use code is excluded, all
30 codes are listed in config, and an unknown code on a residential sale stops the build. The
choice matters: East Haven's change is 55% with the filter and 72% without it. The reasons are
code names plus one general sentence, not a reason for each code.

**ACS denominators: no issues found.** For all 169 towns and both tables, the denominator equals
the table total minus "not computed". Owners with and without a mortgage are combined. The
reliability flags also match my recomputation.

**Member-town lists: no issues found on the built flyers.** All 15 match the towns that HUD's raw
files place in the same area. The safeguard is weak (M3).

## Not checked

- Whether the raw files still match the live sources. I did not download them again.
- The OEWS area table against the BLS page, which was transcribed by hand.
- The ALICE terms of use and the FY 2027 rents.
- Every workbook link, and the full text of the methodology PDF.

## Files

`reperform.py`, `sales_checks.py` and `flyer_text_check.py` are the scripts, each with an
`_output.txt`. `mutation_tests.sh` holds the deliberate breakages (tests A to F). It uses
temporary paths from this session, so it will not run elsewhere unchanged.
