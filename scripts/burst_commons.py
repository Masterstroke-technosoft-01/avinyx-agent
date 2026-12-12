"""Download images from Wikimedia Commons burst categories (recursive, depth 3) with licence info.
-> datasets/burst_v1/raw_commons/*.jpg + meta.json. Only freely licensed files (Commons hosts only free content)."""
import json, re, sys, time
from pathlib import Path
import requests
OUT = Path(__file__).resolve().parents[1] / "datasets/burst_v1/raw_commons"; OUT.mkdir(parents=True, exist_ok=True)
S = requests.Session(); S.headers["User-Agent"] = "civic-dataset-builder/0.1 (research)"
API = "https://commons.wikimedia.org/w/api.php"
def get(params):
    for k in range(6):
        r = S.get(API, params=params, timeout=60)
        if r.status_code == 200 and r.text.startswith("{"): return r.json()
        time.sleep(5 * (k + 1))
    raise RuntimeError(f"Commons API {r.status_code}: {r.text[:200]}")
ROOTS = ["Category:Water main breaks", "Category:Pipe bursts", "Category:Water pipeline leaks", "Category:Damaged water supply in Baracoa"]
def members(cat, t):
    out, cont = [], {}
    while True:
        r = get({"action": "query", "list": "categorymembers", "cmtitle": cat, "cmtype": t, "cmlimit": 500, "format": "json", **cont})
        out += [m["title"] for m in r["query"]["categorymembers"]]
        if "continue" not in r: return out
        cont = r["continue"]
seen, files, q = set(), {}, [(c, 0) for c in ROOTS]
while q:
    c, d = q.pop()
    if c in seen: continue
    seen.add(c)
    for f in members(c, "file"): files.setdefault(f, c)
    if d < 3: q += [(s, d + 1) for s in members(c, "subcat")]
print("categories", len(seen), "files", len(files), flush=True)
meta = json.loads((OUT / "meta.json").read_text()) if (OUT / "meta.json").exists() else {}
titles = [f for f in files if re.search(r"\.(jpe?g|png|webp)$", f, re.I)]
for i in range(0, len(titles), 40):
    chunk = [t for t in titles[i:i + 40] if t not in meta]
    if not chunk: continue
    r = get({"action": "query", "titles": "|".join(chunk), "prop": "imageinfo", "iiprop": "url|extmetadata",
                 "iiurlwidth": 800, "format": "json"})
    for p in r["query"]["pages"].values():
        ii = (p.get("imageinfo") or [{}])[0]; em = ii.get("extmetadata", {})
        url = ii.get("thumburl") or ii.get("url")
        if not url: continue
        name = re.sub(r"[^A-Za-z0-9._-]", "_", p["title"][5:])[:120]
        name = Path(name).stem + ".jpg"
        try:
            rr = S.get(url, timeout=60); rr.raise_for_status(); b = rr.content; (OUT / name).write_bytes(b)
        except Exception as ex:
            print("fail", p["title"], ex); continue
        meta[p["title"]] = {"file": name, "category": files[p["title"]], "license": em.get("LicenseShortName", {}).get("value"),
                            "artist": re.sub("<[^>]+>", "", em.get("Artist", {}).get("value", ""))[:120], "source": ii.get("descriptionurl")}
        time.sleep(1.0)
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1)); print(len(meta), flush=True)
