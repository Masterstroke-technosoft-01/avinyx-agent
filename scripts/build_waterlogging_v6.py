r"""
Build datasets/waterlogging_v6 = waterlogging_v5 + normal / wet road cameras from many new places + a flooded underpass,
and the Kaggle upload folder. Goal: fewer false flood alarms on cameras the model has never seen (v5: 43/260 on cctv_test).
New sources (reviewed on contact sheets 2026-12-07; keep this list for attribution):
  chi    Kaggle ryankraus/traffic-camera-object-detection          CC0        normal, 1-2 frames per camera, logos cropped
  aau    Kaggle aalborguniversity/aau-rainsnow                     CC BY 4.0  normal, rain / snow / night junctions
  gbs    Roboflow gbs/water-logging-detection-dhvez                CC BY 4.0  normal canals + wet streets, unused cameras only
  ft     Roboflow floodtrafficsolution/flood_traffic_solution      CC BY 4.0  normal road scenes
  under  Roboflow medicisoft-p9adn/safetysystem_underpass_flood    CC BY 4.0  flooding, ONE underpass -> few frames, train only
Validation uses whole cameras. Images matching a benchmark or a user photo are dropped.
Train copies of the CCTV floods are repeated (x3) because normal CCTV now outnumbers them heavily.
Usage: .venv\Scripts\python.exe scripts\build_waterlogging_v6.py
"""
import hashlib, io, json, re, shutil, sys, zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_waterlogging_v2 import DS, dh, imgs, orb, orb_match  # noqa: E402

KD, RF = DS / "_kaggle_downloads", DS / "_roboflow_downloads"
BASE, OUT, UP = DS / "waterlogging_v5", DS / "waterlogging_v6", DS / "_kaggle_upload" / "civic-flood-v6"
AAU_VAL = {"Ringvej", "Hobrovej"}
GBS = {"JL-LINGKUNGAN": 12, "GG-JENGGOT": 12, "JL-SWADARMA": 6, "KOMPLEK-JOGLO-BARU": 4, "SHOP": 8, "SESC": 8}
GBS_VAL = {"GG-JENGGOT", "SESC"}
UNDER = [(1, 664, 10), (935, 1585, 7), (2073, 2614, 10), (2939, 3156, 4), (3643, 3968, 5), (4564, 5376, 9)]  # skips black / blurred parts
FT_SKIP = {247, 257, 283, 255, 385, 324, 585, 577}  # motorbike close-ups, letterboxed stock video


def spread(v, n):
    return [v[int(i * len(v) / n)] for i in range(n)] if len(v) > n else list(v)


def is_val(key, share=0.2):
    return int(hashlib.md5(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF < share


def originals(folder):
    """original photo name -> one extracted file (Roboflow exports hold several augmented copies)"""
    o = {}
    for k, v in json.loads((RF / folder / "basenames.json").read_text()).items():
        if not k.endswith(".txt"):
            o.setdefault(Path(v).stem.split(".rf.")[0], RF / folder / k)
    return o


def collect():
    """yield (source, camera, split, class, PIL image)"""
    with zipfile.ZipFile(KD / "v6_chicago" / "traffic-camera-object-detection.zip") as z:
        cams = defaultdict(list)
        for n in sorted(z.namelist()):
            if re.search(r"/(valid|test)/images/", n):  # train split is mosaics
                cams[re.sub(r"[-_]\d+_jpg$|_jpg$", "", Path(n).stem.split(".rf.")[0])].append(n)
        for cam, v in sorted(cams.items()):
            road = cam.split("-at-")[-1].rsplit("-", 1)[0] + cam.split("-at-")[0]  # all directions of a junction together
            ims = []
            for n in v:
                im = Image.open(io.BytesIO(z.read(n))).convert("RGB")
                w, h = im.size
                ims.append(im.crop((int(.02 * w), int(.06 * h), int(.98 * w), int(.82 * h))))
            ims.sort(key=lambda i: np.asarray(i.convert("L")).mean())
            keep = ims[:1]
            if len(ims) > 1 and np.asarray(ims[0].convert("L")).mean() < 75:  # dark frame + a day frame
                keep.append(ims[-1])
            for im in keep:
                yield "chi", cam, "val" if is_val(road) else "train", "normal", im
    with zipfile.ZipFile(KD / "v6_aau" / "aau-rainsnow.zip") as z:
        sc = defaultdict(list)
        for n in sorted(z.namelist()):
            p = n.split("/")
            if len(p) == 3 and p[0] != "aaurainsnow" and p[2].startswith("cam1") and n.endswith(".png"):
                sc[p[1]].append(n)
        for s, v in sorted(sc.items()):
            for n in spread(v, 9):
                yield "aau", s, "val" if s.split("-")[0] in AAU_VAL else "train", "normal", Image.open(io.BytesIO(z.read(n))).convert("RGB")
    o = originals("ex_gbs__water-logging-detection-dhvez")
    for cam, n in GBS.items():
        for b in spread(sorted(b for b in o if cam in b.upper()), n):
            yield "gbs", cam, "val" if cam in GBS_VAL else "train", "normal", Image.open(o[b]).convert("RGB")
    # road scenes: greedy clustering on 16x16 thumbnails, one image per scene with >= 4 photos
    P = list(originals("ex_floodtrafficsolution__flood_traffic_solution").values())
    C, A = [], []
    for p in P:
        a = np.asarray(Image.open(p).convert("L").resize((16, 16)), float).flatten()
        f = (a - a.mean()) / (a.std() + 1e-6) / 16
        s = [c @ f for c in C]
        if s and max(s) >= .72:
            A.append(int(np.argmax(s)))
        else:
            C.append(f); A.append(len(C) - 1)
    for c, n in Counter(A).most_common():
        if n >= 4 and c not in FT_SKIP:
            yield "ft", f"scene{c}", "train", "normal", Image.open(P[A.index(c)]).convert("RGB")  # few cameras: train only
    fr = sorted((int(m.group(1)), p) for b, p in originals("ex_medicisoft-p9adn__safetysystem_underpass_flood").items()
                if (m := re.match(r"frame(\d+)_jpg", b)))
    for a, b, n in UNDER:
        for _, p in spread([x for x in fr if a <= x[0] <= b], n):
            yield "under", "underpass", "train", "flooding", Image.open(p).convert("RGB")


def main():
    user = imgs(DS / "hazard_user_floods")
    held = imgs(DS / "hazard_realworld_test") + imgs(DS / "cctv_test") + user + imgs(DS / "flood_street_v5" / "test")
    H, UO = np.stack([dh(p) for p in held]), [o for o in map(orb, user) if o is not None]
    for d in (OUT, UP):
        if d.exists():
            shutil.rmtree(d)
    st = Counter()
    for sp in ("train", "val", "test"):
        for c in ("flooding", "normal"):
            (OUT / sp / c).mkdir(parents=True)
            for p in imgs(BASE / sp / c):
                if sp != "test" and (H != dh(p)).sum(1).min() <= 10:
                    st["old_leak_dropped"] += 1
                    continue
                shutil.copy2(p, OUT / sp / c / p.name)
                if sp == "train" and c == "flooding" and re.match(r"st5_(bkk|jkt)_", p.name):
                    for k in (2, 3):
                        shutil.copy2(p, OUT / sp / c / f"{p.stem}_rep{k}{p.suffix}")
                    st["cctv_flood_repeated"] += 1
    man = []
    for i, (src, cam, sp, c, im) in enumerate(collect()):
        im.thumbnail((640, 640))
        dst = OUT / sp / c / f"v6_{src}_{re.sub(r'[^A-Za-z0-9]+', '-', cam)}_{i:04d}.jpg"
        im.save(dst, quality=92)
        o = orb(dst) if c == "flooding" else None
        if (H != dh(dst)).sum(1).min() <= 20 or (o is not None and any(orb_match(o, u) >= 25 for u in UO)):
            dst.unlink(); st[f"leak_dropped_{src}"] += 1
            continue
        st[f"{src}_{sp}_{c}"] += 1
        man.append({"file": str(dst.relative_to(OUT)).replace("\\", "/"), "source": src, "camera": cam})
    (OUT / "manifest_v6.json").write_text(json.dumps(man, indent=1))
    tr = {m["source"] + m["camera"] for m in man if m["file"].startswith("train")}
    va = {m["source"] + m["camera"] for m in man if m["file"].startswith("val")}
    assert not tr & va, tr & va
    print(dict(st))
    print({f"{s}/{c}": len(imgs(OUT / s / c)) for s in ("train", "val", "test") for c in ("flooding", "normal")})
    shutil.copytree(OUT, UP / "waterlogging_v6")
    (UP / "weights").mkdir()
    shutil.copy2(DS.parent / "runs/kaggle_flood_v5/waterlogging_v5_best.pt", UP / "weights")
    shutil.copy2(DS.parent / "app/models/weights/waterlogging_v2_best.backup_v2.pt", UP / "weights" / "waterlogging_v2_best.pt")
    (UP / "dataset-metadata.json").write_text(json.dumps(
        {"title": "civic-flood-v6", "id": "vipul0001/civic-flood-v6", "licenses": [{"name": "other"}]}))


if __name__ == "__main__":
    main()
