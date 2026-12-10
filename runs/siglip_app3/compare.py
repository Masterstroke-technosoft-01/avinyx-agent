"""Live vs SigLIP flood+garbage (siglip_app2) vs + flood veto (siglip_app3), citizen photos."""
import json
from collections import Counter
def L(f): return {(x[0], x[2]): x for x in map(json.loads, open(f))}
R = {"live": L("runs/flood_rule/pipe_copy_citizen.jsonl"), "siglip": L("runs/siglip_app2/pipe_copy_citizen.jsonl"),
     "siglip+veto": L("runs/siglip_app3/pipe_copy_citizen.jsonl")}
ks = set.intersection(*map(set, R.values())); print("photos in all runs:", len(ks))
print(f"{'':<26}" + "".join(f"{k:>14}" for k in R))
for s in ("underpass", "realworld", "street", "user", None):
    for lab, name in (("flood", "floods"), ("other", "false floods")):
        sel = [k for k in ks if (s is None or k[0] == s) and ((R["live"][k][1] == "flood") == (lab == "flood"))]
        if sel: print(f"{(s or 'ALL') + ' ' + name:<26}" + "".join(f"{sum(R[r][k][3] for k in sel):>8}/{len(sel):<5}" for r in R))
print(f"{'potholes found':<26}" + "".join(f"{sum('road_hazard_pothole' in R[r][k][5] for k in ks if R['live'][k][1]=='pothole'):>14}" for r in R))
print(f"{'garbage flagged':<26}" + "".join(f"{sum('sanitation_waste_overflow' in R[r][k][5] for k in ks):>14}" for r in R))
lost = [k for k in ks if R["live"][k][1] == "flood" and R["siglip"][k][3] and not R["siglip+veto"][k][3]]
print("floods lost by veto:", lost)
F = {"water_drainage_issue", "pipeline_burst_drainage", "no_civic_hazard_detected", None}
print("other hazards changed by veto:", sum(set(R["siglip"][k][5]) - F != set(R["siglip+veto"][k][5]) - F for k in ks))
