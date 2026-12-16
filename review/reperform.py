"""Throwaway independent recomputation. Imports nothing from src/ctami.

Run: .venv/bin/python -I review/reperform.py
Reads data/raw (plus the two data/manual files, which have no raw copy) and compares with
data/processed/town_metrics.csv. Arithmetic uses exact fractions, not the project's helpers.
"""
import csv, glob, hashlib, json, math, random, re, statistics
from collections import defaultdict
from fractions import Fraction as F
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
one = lambda pat: Path(sorted(glob.glob(str(RAW / pat)))[-1])

# ---- town choice -------------------------------------------------------------------
SCRCOG = ["Bethany", "Branford", "East Haven", "Guilford", "Hamden", "Madison", "Meriden",
          "Milford", "New Haven", "North Branford", "North Haven", "Orange", "Wallingford",
          "West Haven", "Woodbridge"]
SEED = 20261215  # today's date, fixed before looking at any result
picked = random.Random(SEED).sample([t for t in SCRCOG if t not in ("Branford", "Hamden")], 3)
TOWNS = ["Branford", "Hamden", *picked]
print("random.Random(%d).sample(13 other SCRCOG towns, 3) ->" % SEED, picked)


def rnd(x, step=F(1)):
    """Half up, for non-negative and negative values (away from zero)."""
    q = abs(F(x)) / F(step)
    n = math.floor(q + F(1, 2)) * F(step)
    return n if x >= 0 else -n


# ---- crosswalk straight from the Census file ------------------------------------------
cw = {}
for row in csv.reader(one("census_ct_crosswalk/*/*/crosswalk.txt").open(encoding="utf-8-sig"), delimiter="|"):
    geo = [c for c in row if re.fullmatch(r"09\d{8}", c)]
    name = [c for c in row if c.endswith(" town")]
    if len(geo) == 2 and name:
        cw[name[0][:-5]] = {"old": geo[0], "new": geo[1],
                            "region": next(c for c in row if c.endswith("Planning Region"))}
print("crosswalk towns:", len(cw))

# ---- HUD ------------------------------------------------------------------------------
il_dir = one("hud_income_limits/*/*/manifest.json").parent
il = {t: json.loads((il_dir / f"{c['new']}.json").read_text())["data"] for t, c in cw.items()}
fmr = {r["fips_code"]: r for r in json.loads(
    one("hud_fmr/*/*/statedata.json").read_text())["data"]["counties"]}

# ---- Census ---------------------------------------------------------------------------
acs = {}
for table in ("B25070", "B25091"):
    head, *rows = json.loads(one(f"census_acs5/*/*/{table}.json").read_text())
    acs[table] = {r[head.index("GEO_ID")][-10:]: dict(zip(head, r)) for r in rows}


def burden(rec, table, hit, rest):
    def add(cells):
        e = [int(rec[f"{table}_{c:03}E"]) for c in cells]
        m = [int(rec[f"{table}_{c:03}M"]) for c in cells]
        zero = max([mm for ee, mm in zip(e, m) if ee == 0] or [0])
        return sum(e), sum(mm**2 for ee, mm in zip(e, m) if ee) + zero**2
    n, n2 = add(hit)
    d, d2 = add(hit + rest)
    p = n / d
    inside = n2 - p * p * d2
    if inside < 0:
        inside = n2 + p * p * d2
    # independent denominator check: total minus "not computed"
    bad = {"B25070": [11], "B25091": [12, 23]}[table]
    alt = int(rec[f"{table}_001E"]) - sum(int(rec[f"{table}_{c:03}E"]) for c in bad)
    assert alt == d, (rec["NAME"], table, alt, d)
    return F(n, d) * 100, math.sqrt(inside) / d * 100


# ---- sales ----------------------------------------------------------------------------
TYPES = {"Single Family", "Condo", "Two Family", "Three Family", "Four Family"}
sales, odd_dates = defaultdict(list), 0
for path in sorted(glob.glob(str(RAW / "ct_opm_sales/*/*/sales_*.csv"))):
    for r in csv.DictReader(open(path, encoding="utf-8")):
        if r["residentialtype"] in TYPES and not r["nonusecode"].strip() and r["daterecorded"]:
            y, m = int(r["daterecorded"][:4]), int(r["daterecorded"][5:7])
            if y < 100:
                odd_dates += 1
                y += 2000
                if not (int(r["listyear"]), 10) <= (y, m) <= (int(r["listyear"]) + 1, 9):
                    continue
            sales[r["town"]].append((y, m, F(r["saleamount"])))


def price(town, year):
    got = [s for s in sales[town] if s[0] == year]
    pooled = len(got) < 20
    if pooled:
        got = [s for s in sales[town] if year - 1 <= s[0] <= year + 1]
    return (statistics.median([s[2] for s in got]) if len(got) >= 20 else None, len(got),
            "pooled" if pooled else sorted({s[1] for s in got}))


# ---- wages and ALICE ------------------------------------------------------------------
oews = {r["planning_region"]: r["oews_area_code"] for r in csv.DictReader(
    (ROOT / "data/manual/bls_oews_areas/oews_area_by_region_2025-05.csv").open())}
wage = {}
for path in sorted(glob.glob(str(RAW / "bls_oews_wages/*/*/wages_*.json"))):
    for s in json.loads(Path(path).read_text())["Results"]["series"]:
        wage[s["seriesID"]] = [d["value"] for d in s["data"]]
sheet = openpyxl.load_workbook(next((ROOT / "data/manual/united_way_alice").glob("*.xlsx")),
                               read_only=True)["Subcounty"].iter_rows(values_only=True)
head = next(sheet)
alice = {r["GEO.id2"]: r for r in (dict(zip(head, x)) for x in sheet)
         if r["Type"] == "Sub_County" and str(r["Year"]) == "2024"}

# ---- recompute ------------------------------------------------------------------------
SOC = ["25-2021", "21-1021", "29-1123", "29-1141", "31-1131", "37-2012", "47-2061", "35-2014",
       "41-2031", "33-3051"]


def recompute(t):
    g, d, out = cw[t]["new"], il[t], {}
    out["ami_4person"] = F(d["median_income"])
    for pct, k in ((30, "extremely_low"), (50, "very_low"), (80, "low")):
        for p in range(1, 9):
            out[f"il{pct}_p{p}"] = F(d[k][f"il{pct}_p{p}"])
    out["il80_p1_hourly"] = rnd(out["il80_p1"] / 2080, F(1, 100))
    out["affordable_housing_cost_80_p1"] = rnd(out["il80_p1"] * F(3, 10) / 12)
    base = out["ami_1person"] = out["il50_p1"] * 2
    for pct in range(20, 151, 10):
        out[f"ladder_{pct}"] = rnd(base * pct / 100, F(50))
        out[f"ladder_hourly_{pct}"] = rnd(out[f"ladder_{pct}"] / 2080, F(1, 100))
    out["fmr_2br"] = F(fmr[g]["Two-Bedroom"])
    out["housing_wage_2br"] = rnd(out["fmr_2br"] * 12 / F(3, 10) / 2080, F(1, 100))
    (b, nb, _), (l, nl, _) = price(t, 2018), price(t, 2024)
    b, l = (None if x is None else rnd(x) for x in (b, l))
    out |= {"sale_price_base": b, "sale_count_base": F(nb), "sale_price_latest": l,
            "sale_count_latest": F(nl),
            "sale_price_change": rnd((l / b - 1) * 100, F(1, 10000)) if b and l else None}
    moe = {}
    for mid, table, hit, rest in (
        ("renters_cost_burdened", "B25070", [7, 8, 9, 10], [2, 3, 4, 5, 6]),
        ("owners_cost_burdened", "B25091", [8, 9, 10, 11, 19, 20, 21, 22],
         [3, 4, 5, 6, 7, 14, 15, 16, 17, 18])):
        share, m = burden(acs[table][g], table, hit, rest)
        moe[mid] = m
        out[mid] = None if m > 30 else rnd(share, F(1, 10000))
    for s in SOC:
        v = wage[f"OEUM{oews[cw[t]['region']]}000000{s.replace('-', '')}13"]
        out[f"wage_{s}"] = F(v[0]) if v and v[0].replace(".", "").isdigit() else None
    a = alice[g]
    out["alice_below_threshold"] = rnd(
        F(a["Poverty.Households"] + a["ALICE.Households"], a["Households"]) * 100, F(1, 10000))
    return out, moe


def compare(towns, show):
    published = defaultdict(dict)
    for r in csv.DictReader((ROOT / "data/processed/town_metrics.csv").open()):
        published[r["town"]][r["metric_id"]] = r
    bad = n = 0
    for t in towns:
        mine, moe = recompute(t)
        theirs = published[t]
        if set(mine) != set(theirs):
            bad += 1
            print("  MISMATCH metric ids", t, set(mine) ^ set(theirs))
        for k in sorted(set(mine) & set(theirs)):
            n += 1
            v = F(theirs[k]["value"]) if theirs[k]["value"] else None
            if v != mine[k]:
                bad += 1
                print("  MISMATCH", t, k, "mine", mine[k], "theirs", v)
            if k in moe and abs(float(theirs[k]["moe"]) - moe[k]) > 0.0501:
                bad += 1
                print("  MISMATCH moe", t, k, moe[k], theirs[k]["moe"])
        if show:
            f = lambda k: "suppressed" if mine[k] is None else f"{float(mine[k]):,.2f}"
            print(f"  {t}: " + "; ".join(f"{k}={f(k)}" for k in (
                "ami_4person", "ami_1person", "il80_p1", "fmr_2br", "housing_wage_2br",
                "sale_price_base", "sale_count_base", "sale_price_latest", "sale_count_latest",
                "sale_price_change", "renters_cost_burdened", "owners_cost_burdened",
                "alice_below_threshold")))
            print("     months with sales: 2018", price(t, 2018)[2], " 2024", price(t, 2024)[2])
    print(f"  {n} values compared in {len(towns)} towns, {bad} mismatches")


print("\nFIVE TOWNS")
compare(TOWNS, True)
print("\nALL 169 TOWNS (same script)")
compare(sorted(cw), False)

# ---- crosswalk and HUD member lists ------------------------------------------------------
print("\nCROSSWALK")
ref = {r["town"]: r for r in csv.DictReader((ROOT / "data/reference/towns.csv").open())}
print("  towns.csv differs from raw for:", [t for t in cw if (
    ref[t]["old_geoid"], ref[t]["new_geoid"], ref[t]["planning_region"], ref[t]["hud_area_name"],
    ref[t]["hud_rent_area_name"], ref[t]["oews_area_code"]) != (
    cw[t]["old"], cw[t]["new"], cw[t]["region"], il[t]["area_name"],
    fmr[cw[t]["new"]]["metro_name"], oews[cw[t]["region"]])])
print("  codes unchanged old->new:", sum(c["old"] == c["new"] for c in cw.values()))
print("  HUD reply names a different town:", [t for t in cw if il[t]["town_name"] != t + " town"])
for table in acs:
    print(f"  {table} row names a different town:",
          [t for t in cw if not acs[table][cw[t]["new"]]["NAME"].startswith(t + " town,")])

print("\nMEMBER LISTS ON BUILT FLYERS (build/json) vs HUD raw area_name")
for path in sorted((ROOT / "build/json").glob("*.json")):
    data = json.loads(path.read_text())
    if "page1" not in data:
        continue
    t = data["town"]
    text = "".join(p["text"] for p in data["page1"]["area"] if p["kind"] != "note")
    listed = re.search(r"also includes: (.*?)\.", text)[1].split(", ")
    want = sorted(x for x in cw if il[x]["area_name"] == il[t]["area_name"] and x != t)
    print(f"  {t}: {'ok' if listed == want else 'WRONG'} ({len(listed)} others)")

print("\nRAW CHECKSUMS")
n = wrong = 0
for m in glob.glob(str(RAW / "**/manifest.json"), recursive=True):
    for e in json.loads(Path(m).read_text())["files"]:
        n += 1
        wrong += hashlib.sha256((Path(m).parent / e["name"]).read_bytes()).hexdigest() != e["sha256"]
print(f"  {n} files, {wrong} do not match their manifest")
