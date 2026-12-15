"""Burst v2 TRAINING candidates (Indian-style / road-level gushing): Openverse + Wikimedia Commons file search.
-> datasets/burst_v2/_candidates + meta.json. Reviewed by eye; leak-checked against all test sets before use."""
import json, re, time
from pathlib import Path
import requests
OUT = Path(__file__).resolve().parents[1] / "datasets/burst_v2/_candidates"
S = requests.Session(); S.headers["User-Agent"] = "civic-dataset-builder/0.1 (research)"
meta = json.loads((OUT / "meta.json").read_text()) if (OUT / "meta.json").exists() else {}
def save(key, url, info):
    if key in meta: return
    try:
        b = S.get(url, timeout=60); b.raise_for_status()
        if len(b.content) < 5000: return
    except Exception: return
    name = re.sub(r"[^A-Za-z0-9._-]", "_", key)[:60] + ".jpg"; (OUT / name).write_bytes(b.content)
    meta[key] = {"file": name, **info}; time.sleep(0.5)
OV = ["pipeline burst india", "water pipe burst india", "pipeline leak road india", "water leakage road", "pipe burst mumbai",
      "water pipeline leak", "water leak road", "pipe leak street", "water gushing road", "water pipeline damage",
      "broken pipe water street", "water fountain leak street", "burst pipe water spraying", "leaking water main",
      "pipeline burst", "water supply pipeline leak", "road digging water leak", "water main leak"]
for q in OV:
    for page in (1, 2, 3):
        for k in range(5):
            r = S.get("https://api.openverse.org/v1/images/", params={"q": q, "page": page, "page_size": 20}, timeout=60)
            if r.status_code == 200: break
            time.sleep(10 * (k + 1))
        if r.status_code != 200: break
        res = r.json().get("results", [])
        for it in res:
            save("ov_" + it["id"], it.get("thumbnail") or it.get("url"), {"title": it.get("title"), "license": f'{it.get("license")} {it.get("license_version")}',
                 "creator": it.get("creator"), "source": it.get("foreign_landing_url"), "query": q})
        (OUT / "meta.json").write_text(json.dumps(meta, indent=1)); print("ov", q, page, len(meta), flush=True)
        if len(res) < 20: break
API = "https://commons.wikimedia.org/w/api.php"
def get(params):
    for k in range(6):
        r = S.get(API, params=params, timeout=60)
        if r.status_code == 200 and r.text.startswith("{"): return r.json()
        time.sleep(5 * (k + 1))
    return {}
for q in ["pipeline burst", "water pipe leak road", "water leakage pipeline India", "burst pipe water", "water main leak", "leaking pipe road"]:
    r = get({"action": "query", "generator": "search", "gsrsearch": q, "gsrnamespace": 6, "gsrlimit": 50, "prop": "imageinfo",
             "iiprop": "url|extmetadata", "iiurlwidth": 800, "format": "json"})
    for p in (r.get("query", {}).get("pages", {}) or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]; em = ii.get("extmetadata", {})
        if not re.search(r"\.(jpe?g|png|webp)$", p["title"], re.I): continue
        save("wc_" + p["title"][5:], ii.get("thumburl") or ii.get("url"), {"title": p["title"], "license": em.get("LicenseShortName", {}).get("value"),
             "creator": re.sub("<[^>]+>", "", em.get("Artist", {}).get("value", ""))[:120], "source": ii.get("descriptionurl"), "query": q})
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1)); print("wc", q, len(meta), flush=True)
