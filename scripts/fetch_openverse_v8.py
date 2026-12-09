r"""
Openly licensed photos (Openverse: Flickr etc.) of the flooded underpasses the app misses, plus dry look-alikes.
The search group is NOT a label. Licence / author per photo in datasets/underpass_v8/openverse_manifest.json.
Usage: .venv\Scripts\python.exe scripts\fetch_openverse_v8.py   (resumes; anonymous API, so few requests)
"""
import hashlib, io, json, time
from pathlib import Path

import requests
from PIL import Image

D = Path(__file__).resolve().parent.parent / "datasets" / "underpass_v8"
OUT, MAN = D / "openverse", D / "openverse_manifest.json"
Q = {"flooded": ["flooded road reflection", "flood water reflection street", "flooded underpass reflection", "flooded road still water",
                 "flooded underpass", "underpass flood", "flooded subway road", "flooded tunnel road", "flooded road under bridge",
                 "flooded railway bridge road", "waterlogging underpass", "waterlogged road india", "flooded road india monsoon",
                 "flooded street mumbai", "flooded street chennai", "flooded street dhaka", "flooded street bangkok", "flooded street jakarta",
                 "flooded street manila", "car stranded flood underpass", "wading flooded street", "flooded car park", "flooded pedestrian underpass",
                 "flooded ramp", "muddy water street flood", "flash flood road cars"],
     "dry": ["wet road reflection", "wet street reflection night", "road underpass india", "railway underpass road", "underpass concrete walls road", "road tunnel entrance ramp", "wet road underpass rain",
             "car park ramp concrete"]}
S = requests.Session()
S.headers["User-Agent"] = "image-dataset-fetch/1.0"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    man = json.loads(MAN.read_text(encoding="utf-8")) if MAN.exists() else {"queries": [], "photos": {}}
    for k, qs in Q.items():
        for q in qs:
            if q in man["queries"]:
                continue
            n = 0
            for page in (1, 2, 3):
                r = S.get("https://api.openverse.org/v1/images/", params={"q": q, "page": page, "page_size": 20, "license_type": "modification",
                                                                        "category": "photograph"}, timeout=60)
                if r.status_code == 429:
                    print("rate limited", r.headers.get("Retry-After"), flush=True)
                    MAN.write_text(json.dumps(man, indent=1, ensure_ascii=False), encoding="utf-8")
                    return
                if r.status_code != 200:
                    print(q, page, "HTTP", r.status_code, r.text[:120])
                    break
                res = r.json().get("results", [])
                for x in res:
                    f = hashlib.md5(x["id"].encode()).hexdigest()[:10] + ".jpg"
                    if f in man["photos"]:
                        continue
                    try:
                        b = S.get(x["url"], timeout=40)
                        b.raise_for_status()
                        im = Image.open(io.BytesIO(b.content)).convert("RGB")
                        if min(im.size) < 200:
                            continue
                        im.thumbnail((960, 960))
                        im.save(OUT / f, quality=90)
                    except Exception:
                        continue
                    man["photos"][f] = {"k": k, "q": q, "title": x.get("title"), "page": x.get("foreign_landing_url"),
                                        "lic": f"{x.get('license')} {x.get('license_version')}", "artist": x.get("creator"), "source": x.get("source")}
                    n += 1
                    time.sleep(.15)
                time.sleep(4)
                if len(res) < 20:
                    break
            man["queries"].append(q)
            MAN.write_text(json.dumps(man, indent=1, ensure_ascii=False), encoding="utf-8")
            print(k, "|", q, "|", n, "new", flush=True)
    print("total", len(man["photos"]))


if __name__ == "__main__":
    main()
