# Manual files

Files that cannot be fetched by script. `SHA256SUMS` holds their checksums, and the
pipeline refuses a file that does not match.

## bls_oews_areas/oews_area_by_region_2025-05.csv

The OEWS wage area for each of Connecticut's nine planning regions. bls.gov answers
scripts with status 403, so this was transcribed on 2026-12-15 from the page as shown
in a web browser.

To check it: open https://www.bls.gov/oes/2025/may/ct_counties.htm, go to
"Connecticut", and compare the nine lines. The area code is the number in each link.
The pipeline also checks every metropolitan row against the OMB delineation file.

## united_way_alice/2026 ALICE - Connecticut Data Sheet.xlsx

Downloaded by hand on 2026-12-15, because the site answers scripts with status 403.

**Not included in this repository**, because it is not ours to republish. To rebuild,
download it as described below and save it in `data/manual/united_way_alice/` under the
name above.

To check it: open https://www.unitedforalice.org/county-reports/connecticut, click
"DATA SHEET", and compare the file's SHA-256 with `SHA256SUMS`. Town figures are on the
"Subcounty" sheet, in rows whose Type is "Sub_County".
