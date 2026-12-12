"""Existing app traffic rule (TrafficCongestionAgent on the app's own context) on the traffic held-out sets."""
import json, os, sys, logging
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
os.environ["YOLO_CONFIG_DIR"] = str(ROOT / ".ultralytics"); logging.disable(logging.WARNING)
from app.services.orchestrator import orchestrator
from app.services.agents.traffic_congestion_agent import TrafficCongestionAgent
ag = TrafficCongestionAgent(); s = json.loads((ROOT / "runs/kaggle_traffic_siglip/test_scores.json").read_text())
D = ROOT / "datasets"; sub = {"traffic_test": "traffic_test", "traffic_india_test": "traffic_india_test", "cctv_test": "cctv_test",
                              "realworld": "hazard_realworld_test", "video_normal": "video_fire_test"}
out = {}
for k in s:
    st, n = k.split("|", 1); ctx = orchestrator.prepare_context(str(D / sub[st] / n))
    if ctx is None: continue
    e = ag.evaluate(ctx); out[k] = (e.confidence if e and e.detected else 0.0)
(ROOT / "runs/kaggle_traffic_siglip/existing_rule.json").write_text(json.dumps(out)); print("saved", len(out))
