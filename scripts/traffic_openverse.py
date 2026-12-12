"""Collect traffic photos from Openverse (openly licensed) -> datasets/traffic_openverse/<jam|clear>/ + meta.json.
Label comes from the query; build_upload.py re-checks it with the YOLO vehicle count."""
import json, time
from pathlib import Path
import requests
OUT = Path(__file__).resolve().parents[1] / "datasets/traffic_openverse"
S = requests.Session(); S.headers["User-Agent"] = "civic-dataset-builder/0.1 (research)"
Q = {"jam": ["traffic jam india", "traffic jam delhi", "traffic jam mumbai", "traffic jam bangalore", "traffic jam kolkata",
             "traffic congestion india", "gridlock road india", "traffic jam dhaka", "traffic jam kathmandu", "traffic jam pakistan",
             "traffic jam city", "rush hour traffic jam", "traffic congestion highway", "bumper to bumper traffic", "traffic gridlock street",
             "auto rickshaw traffic jam", "crowded road vehicles india"],
     "clear": ["empty road india", "empty street india", "highway india", "road india", "street india", "deserted road city",
               "empty highway", "quiet street", "city street road", "national highway india", "flyover india road", "road lockdown india empty",
               "light traffic road", "street with few cars"]}
meta = json.loads((OUT / "meta.json").read_text()) if (OUT / "meta.json").exists() else {}
for lab, qs in Q.items():
    (OUT / lab).mkdir(parents=True, exist_ok=True)
    for q in qs:
        for page in (1, 2, 3):
            for k in range(5):
                try:
                    r = S.get("https://api.openverse.org/v1/images/", params={"q": q, "page": page, "page_size": 20}, timeout=60)
                    if r.status_code == 200: break
                except Exception:
                    pass
                time.sleep(10 * (k + 1))
            else:
                print("fail", q, page, flush=True); continue
            for it in r.json().get("results", []):
                if it["id"] in meta: continue
                url = it.get("thumbnail") or it.get("url")
                try:
                    b = S.get(url, timeout=60); b.raise_for_status()
                    if len(b.content) < 5000: continue
                except Exception:
                    continue
                name = it["id"][:12] + ".jpg"; (OUT / lab / name).write_bytes(b.content)
                meta[it["id"]] = {"file": f"{lab}/{name}", "label": lab, "title": it.get("title"),
                                  "license": f'{it.get("license")} {it.get("license_version")}', "creator": it.get("creator"),
                                  "source": it.get("foreign_landing_url"), "query": q}
                time.sleep(0.3)
            (OUT / "meta.json").write_text(json.dumps(meta, indent=1)); print(lab, q, page, len(meta), flush=True)
print("DONE", len(meta))
