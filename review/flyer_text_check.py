"""Throwaway: every dollar/percent figure on the five flyers must equal a number recomputed from raw."""
import contextlib, io, json, re, runpy
from fractions import Fraction as F
from pathlib import Path
with contextlib.redirect_stdout(io.StringIO()):
    R = runpy.run_path(str(Path(__file__).with_name("reperform.py")))
rnd, rec = R["rnd"], R["recompute"]
state = json.loads(R["one"]("hud_income_limits_state/*/*/statedata.json").read_text())["data"]["very_low"]["il50_p1"] * 2
# typed from config/constants_2026.yaml: no raw snapshot exists for these four
const = {35235: "min wage 16.94x2080", 15960: "poverty", 994 * 12: "SSI", 4152 * 12: "SocSec", state: "state median"}
for t in R["TOWNS"]:
    m, _ = rec(t)
    d = json.loads((R["ROOT"] / "build/json" / f"{t.lower().replace(' ', '-')}.json").read_text())
    ok = {f"${int(rnd(v)):,}" for v in m.values() if v is not None} | {f"${k:,}" for k in const}
    ok |= {f"${float(v):,.2f}" for k, v in m.items() if v is not None and ("hourly" in k or "wage_2br" in k)}
    ok |= {f"{int(rnd(m[k]))}%" for k in ("sale_price_change", "renters_cost_burdened", "owners_cost_burdened", "alice_below_threshold") if m[k] is not None}
    ok |= {"30%", "100%", "50%", "$50"}  # fixed prose
    for page in (d["page1"], d["page2"]):
        s = json.dumps({k: v for k, v in page.items() if k != "notes"}, ensure_ascii=False)
        figs = re.findall(r"\$[\d,]*\d(?:\.\d\d)?|\d+%", s)
        print(t, len(figs), "figures; unexplained:", [x for x in figs if x not in ok])
