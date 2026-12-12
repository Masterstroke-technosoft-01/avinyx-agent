"""Collect candidate burst TEST photos from Openverse (openly licensed). -> datasets/burst_realworld_test/_candidates + meta.json.
Test-only: never trained on. Reviewed by eye before use."""
import json, re, time, sys
from pathlib import Path
import requests
OUT = Path(__file__).resolve().parents[1] / "datasets/burst_realworld_test/_candidates"
S = requests.Session(); S.headers["User-Agent"] = "civic-dataset-builder/0.1 (research)"
Q = ["water main break", "burst water main", "water main burst street", "broken water main", "burst pipe street flooding",
     "water main geyser", "pipe burst road", "water pipeline burst", "watermain break", "burst main water"]
meta = json.loads((OUT / "meta.json").read_text()) if (OUT / "meta.json").exists() else {}
for q in Q:
    for page in (1, 2):
        for k in range(5):
            r = S.get("https://api.openverse.org/v1/images/", params={"q": q, "page": page, "page_size": 20}, timeout=60)
            if r.status_code == 200: break
            time.sleep(10 * (k + 1))
        if r.status_code != 200: print("fail", q, r.status_code); continue
        for it in r.json().get("results", []):
            if it["id"] in meta: continue
            url = it.get("thumbnail") or it.get("url")
            try:
                b = S.get(url, timeout=60); b.raise_for_status()
                if len(b.content) < 5000: continue
            except Exception:
                continue
            name = it["id"][:12] + ".jpg"; (OUT / name).write_bytes(b.content)
            meta[it["id"]] = {"file": name, "title": it.get("title"), "license": f'{it.get("license")} {it.get("license_version")}',
                              "creator": it.get("creator"), "source": it.get("foreign_landing_url"), "query": q}
            time.sleep(0.5)
        (OUT / "meta.json").write_text(json.dumps(meta, indent=1)); print(q, page, len(meta), flush=True)
