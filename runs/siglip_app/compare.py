"""Live app (runs/flood_rule/pipe_copy_*, code identical to live) vs SigLIP copy (runs/siglip_app/pipe_copy_*)."""
import json
from collections import Counter
def L(f): return {(x[0], x[2]): x for x in map(json.loads, open(f))}
a, b = L("runs/flood_rule/pipe_copy_citizen.jsonl"), L("runs/siglip_app/pipe_copy_citizen.jsonl")
ks = [k for k in a if k in b]; print("citizen photos compared", len(ks), "of", len(a))
for n, X in (("live", a), ("siglip", b)):
    V = [X[k] for k in ks]
    print(f"{n:<7}", " | ".join(f"{s} {sum(x[3] for x in V if x[0]==s and x[1]=='flood')}/{sum(x[0]==s and x[1]=='flood' for x in V)}"
          f" false {sum(x[3] for x in V if x[0]==s and x[1]!='flood')}/{sum(x[0]==s and x[1]!='flood' for x in V)}" for s in ("underpass", "realworld", "street", "user")),
          f"| ALL floods {sum(x[3] for x in V if x[1]=='flood')} false {sum(x[3] for x in V if x[1]!='flood')}/{sum(x[1]!='flood' for x in V)}",
          f"| potholes {sum('road_hazard_pothole' in x[5] for x in V if x[1]=='pothole')}")
print("user photos (live, siglip):", {k[1]: (a[k][3], b[k][3]) for k in ks if k[0] == "user"})
print("main intent changes:", Counter((a[k][1], a[k][4], b[k][4]) for k in ks if a[k][4] != b[k][4]).most_common(15))
F = {"water_drainage_issue", "pipeline_burst_drainage", "no_civic_hazard_detected"}
d = [(k[1], a[k][5], b[k][5]) for k in ks if set(a[k][5]) - F != set(b[k][5]) - F]; print("other hazards changed", len(d), d[:8])
try:
    c, e = L("runs/flood_rule/pipe_copy_cctv.jsonl"), L("runs/siglip_app/pipe_copy_cctv.jsonl")
    d = [(k[1], c[k][5], e[k][5]) for k in c if k in e and c[k][5] != e[k][5]]; print("cctv frames", len(c), len(e), "changed", len(d), d[:8])
except FileNotFoundError: print("cctv not run yet")
