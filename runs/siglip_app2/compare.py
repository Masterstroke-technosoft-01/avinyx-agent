"""Garbage + flood: live app vs SigLIP flood copy (runs/siglip_app) vs SigLIP flood+garbage copy (runs/siglip_app2)."""
import json, sys
from pathlib import Path
sys.path.insert(0, "scripts")
from garbage_siglip import test_items  # noqa: E402
def L(f): return {(x[0], x[2]): x for x in map(json.loads, open(f))} if Path(f).exists() else {}
G, FL = "sanitation_waste_overflow", {"water_drainage_issue", "pipeline_burst_drainage"}
runs = {"live": ("runs/flood_rule", "runs/garbage_siglip/garbage_e2e_live.json"),
        "flood": ("runs/siglip_app", None), "flood+garbage": ("runs/siglip_app2", "runs/siglip_app2/garbage_e2e_copy.json")}
cit = {k: L(f"{d}/pipe_copy_citizen.jsonl") for k, (d, _) in runs.items()}
cc = {k: L(f"{d}/pipe_copy_cctv.jsonl") for k, (d, _) in runs.items()}
e2e = {k: json.loads(Path(f).read_text()) for k, (_, f) in runs.items() if f and Path(f).exists()}
gt_street = {n: y for s, n, p, y in test_items() if s == "street_no_garbage"}
gt_cctv = {n: y for s, n, p, y in test_items() if s == "cctv"}
gt_cit = {n: y for s, n, p, y in test_items() if s == "citizen_garbage_test"}
ks = set.intersection(*[set(v) for v in cit.values() if v]); kc = set.intersection(*[set(v) for v in cc.values() if v]) if all(cc.values()) else set()
print(f"citizen photos in all runs: {len(ks)}, cctv frames in all runs: {len(kc)}")
print(f"{'':<34}" + "".join(f"{k:>15}" for k in runs))
def row(name, f): print(f"{name:<34}" + "".join(f"{f(k):>15}" for k in runs))
row("GARBAGE citizen garbage test 32", lambda k: sum(e2e[k][n] for n, y in gt_cit.items() if y) if k in e2e else "-")
row("false garbage citizen test 57", lambda k: sum(e2e[k][n] for n, y in gt_cit.items() if not y) if k in e2e else "-")
row("false garbage street 387", lambda k: sum(G in cit[k][x][5] for x in ks if x[1] in gt_street))
row("GARBAGE cctv 100", lambda k: sum(G in cc[k][x][5] for x in kc if gt_cctv.get(x[1]) == 1) if kc else "-")
row("false garbage clean cctv 314", lambda k: sum(G in cc[k][x][5] for x in kc if gt_cctv.get(x[1]) == 0) if kc else "-")
row("FLOODS caught 156", lambda k: sum(cit[k][x][3] for x in ks if cit[k][x][1] == "flood"))
row("false floods 668", lambda k: sum(cit[k][x][3] for x in ks if cit[k][x][1] != "flood"))
row("potholes found 126", lambda k: sum("road_hazard_pothole" in cit[k][x][5] for x in ks if cit[k][x][1] == "pothole"))
other = lambda X, x: set(X[x][5]) - FL - {G, "no_civic_hazard_detected", None}
row("other hazards differ vs live (cit)", lambda k: sum(other(cit[k], x) != other(cit["live"], x) for x in ks))
row("other hazards differ vs live (cctv)", lambda k: sum(other(cc[k], x) != other(cc["live"], x) for x in kc) if kc else "-")
