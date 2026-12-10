"""Live app verdicts on datasets/garbage_realworld_test -> runs/garbage_siglip/garbage_e2e_live.json (garbage among hazards)."""
import json, os, sys
from pathlib import Path
ROOT = Path("D:/Civic_System_agent"); sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
from app.services.orchestrator import orchestrator
D = ROOT / "datasets/garbage_realworld_test"; out = {}
for n in sorted(json.loads((D / "labels.json").read_text())):
    r = orchestrator.dispatch_and_orchestrate(str(D / n), "", source="citizen")
    out[n] = "sanitation_waste_overflow" in ({x["intent"] for x in r.get("hazards") or []} | {r.get("intent")})
(ROOT / "runs/garbage_siglip/garbage_e2e_live.json").write_text(json.dumps(out, indent=1)); print("done", sum(out.values()), "/", len(out))
