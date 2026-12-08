r"""
Cut the hand-labelled underpass frames (Creative Commons YouTube, see datasets/video_frames/flood/manifest.json for
title / uploader / licence) into datasets/underpass_v7/{train,val,test}/{flooding,normal}. News banners and tickers are cropped off.
Every PLACE is in exactly one split (the same underpass appears in many news clips).
Labels were made by eye on contact sheets 2026-12-08; frame numbers refer to datasets/underpass_v7/frame_index.json.
Left out on purpose: puddled potholes, shallow film of water, reporters filling the frame, adverts, graphics.
Usage: .venv\Scripts\python.exe scripts\build_underpass_v7.py
"""
import json, shutil
from collections import Counter
from pathlib import Path

from PIL import Image

DS = Path(__file__).resolve().parent.parent / "datasets"
OUT, FR = DS / "underpass_v7", DS / "video_frames" / "flood" / "frames"
F, N = "flooding", "normal"
NEWS, CENTRE = (0, .14, 1, .78), (.2, .12, .8, .84)
# (split, place, class, crop l/t/r/b, frame numbers)
L = [
 ("train", "dausa_bus", F, (0, .18, 1, .84), [2, 3, 5, 9, 10, 11, 12, 14, 15, 21]),
 ("val", "jaipur_ghat", F, (0, .08, 1, 1), [27, 31, 37, 43, 44, 45, 48, 49]),
 ("val", "jaipur_ghat", N, (0, .08, 1, 1), [41, 42]),
 ("train", "ahmedabad", F, (0, .12, 1, .76), [50, 57, 58, 68]),
 ("train", "jaipur_transport", F, (0, .1, 1, 1), [78, 91]),
 ("test", "umroli", F, (0, .06, .93, .74), [102, 103, 104, 105, 107, 108]),
 ("train", "minto", F, (.2, .18, .8, 1), [123, 124, 125, 130, 139, 146]),
 ("train", "minto", F, (.18, .1, .82, .82), [149, 150, 153]),
 ("train", "minto", F, (0, .0, .87, 1), [161, 162, 163, 164, 166, 167, 178, 180]),
 ("train", "andheri", F, NEWS, [200, 203, 204, 205, 305, 307, 310, 312, 316, 319, 321, 358, 390, 391, 394, 395, 396, 400, 403, 404, 407,
                               467, 470, 472, 474, 478, 515, 520, 523, 527, 532]),
 ("train", "andheri", F, CENTRE, [441, 458]),
 ("train", "andheri", F, (0, .12, 1, .85), [456, 457]),
 ("test", "haridwar_ranipur", F, (0, .16, 1, .7), [211, 214, 215, 217, 218]),
 ("val", "kolar", F, (.07, .22, .93, .8), [229, 232, 234, 236, 237, 238, 239]),
 ("train", "navsari", F, (.54, .26, .96, .92), [246, 247, 248, 254]),
 ("train", "kishangarh", F, (0, .1, .88, .74), [547]),
 ("test", "nagpur_bardi", F, (.05, .24, .45, .78), [563, 567, 573]),
 ("train", "haridwar_bhagat", F, (0, .16, 1, .7), [630, 631, 632, 633, 634, 637]),
 ("train", "nagpur_painted", F, (0, .2, 1, .88), [649, 650, 651, 653, 655, 657, 659]),
 ("val", "us_crown", F, (0, 0, 1, 1), [704, 707, 708, 710, 711, 712, 713, 716, 717, 718, 719]),
 ("val", "us_crown", N, (0, 0, 1, 1), [695, 697, 699]),
 ("train", "feletto", F, (0, .22, 1, .84), [771, 774, 776, 778, 779, 781, 782, 784, 996, 998, 1000]),
 ("train", "feletto", F, (0, 0, 1, .82), [994, 1005]),
 ("test", "fano_sud", F, (0, 0, 1, 1), [790, 792, 793, 794, 795]),
 ("train", "fano_lido", F, (0, 0, 1, .80), [804, 805, 806, 832, 836, 837, 848, 877, 881, 886, 888, 889, 890]),
 ("train", "graffiti_ramp", F, (0, 0, 1, 1), [859, 862, 863, 872]),
 ("test", "arezzo", F, (0, 0, 1, 1), [893, 894, 895, 896, 897, 904, 909]),
 ("test", "voghera", F, (0, .14, 1, 1), [928, 933, 934, 940, 951, 953, 954, 955, 956, 958, 961, 962]),
 ("test", "pesaro", N, (0, 0, 1, .84), [807, 808, 812, 821, 822]),
 ("train", "torrette", N, (0, 0, 1, .84), [1045, 1046, 1052, 1059, 1063, 1064]),
 ("train", "manchester", N, (0, 0, 1, 1), [759, 762, 765]),
 ("train", "caltrain", N, (0, 0, 1, 1), [766, 768]),
 ("test", "turbigo", N, (0, 0, 1, .8), [1017, 1019, 1021, 1025, 1034, 1040]),
 ("test", "india_truck", N, (0, .06, 1, .82), [1086, 1087, 1088, 1089, 1090, 1091]),
 ("train", "kampala", N, (0, 0, 1, .84), [1092, 1094, 1095, 1096, 1097, 1100, 1102, 1104, 1106, 1109, 1113, 1114]),
 ("val", "kalanki", N, (.02, 0, 1, .78), [1117, 1118, 1119, 1121, 1122, 1123, 1125, 1129, 1131, 1133]),
 ("train", "karachi_dirt", N, (0, 0, 1, 1), [1143, 1147, 1157, 1165]),
 ("train", "delhi_pragati", N, (0, 0, 1, 1), [1167, 1168, 1171, 1174, 1177, 1180, 1183, 1185, 1188, 1190]),
 # second batch (videos_dry.txt): mostly dry underpasses, many with painted walls; two turned out to be flooded
 ("train", "kevlari", F, (.05, .16, .95, .69), [1465, 1466]),
 ("train", "kevlari", F, (.05, .16, .43, .69), [1467]),
 ("train", "papireddy", F, (.02, .05, .64, .84), [1507, 1509]),
 ("train", "papireddy", F, (.02, .05, .98, .84), [1511, 1512, 1517, 1518]),
 ("train", "papireddy", F, (.03, .22, .45, .9), [1526, 1529]),
 ("train", "thornbury", N, (0, 0, 1, .84), [1230, 1231, 1234, 1236]),
 ("train", "elburton", N, (0, 0, 1, .84), [1265, 1266, 1267, 1269, 1271, 1273, 1276]),
 ("train", "jakarta_colour", N, (0, 0, 1, 1), [1277, 1280, 1282, 1283, 1284, 1285, 1286, 1288]),
 ("train", "budapest", N, (0, 0, 1, .92), [1335, 1337, 1339, 1341, 1343]),
 ("train", "wellington", N, (0, 0, 1, 1), [1345, 1348, 1351, 1353, 1354, 1356]),
 ("train", "hitech_city", N, (.04, .14, .48, .9), [1390, 1392, 1393, 1396, 1398]),
 ("train", "bike_station", N, (0, 0, 1, 1), [1620, 1622, 1625, 1627]),
 ("train", "heerhugowaard", N, (0, 0, 1, 1), [1655, 1656, 1657, 1659]),
 ("train", "white_tunnel", N, (0, 0, 1, 1), [1650, 1653]),
 ("train", "doha", N, (0, 0, 1, 1), [1562, 1564]),
 ("train", "prato", N, (0, 0, 1, 1), [1687]),
 ("train", "martina", N, (0, 0, 1, 1), [1696, 1697]),
 ("train", "stock_hallway", N, (0, 0, 1, 1), [1772, 1774, 1779]),
 ("train", "leake_street", N, (0, 0, 1, 1), [1784, 1785, 1794, 1795]),
 ("train", "sydney", N, (0, 0, .75, 1), [1834, 1836, 1838, 1840, 1842]),
 ("val", "rongankatu", N, (0, 0, 1, 1), [1302, 1304, 1305, 1306, 1307]),
 ("val", "tyne", N, (0, 0, 1, 1), [1318]),
 ("val", "cebu", N, (0, 0, 1, .85), [1582, 1583, 1585, 1586]),
 ("val", "kalanki", N, (0, 0, 1, .78), [1549, 1551, 1552]),
 ("test", "arezzo", N, (0, 0, 1, 1), [1728, 1731, 1732, 1741, 1742]),
 ("test", "hyderabad_old", N, (0, 0, 1, 1), [1496, 1497, 1498]),
 ("test", "viserba", N, (0, 0, .86, 1), [1718, 1721, 1722]),
 ("test", "schelfhorst", N, (0, 0, 1, .84), [1761, 1765, 1767, 1768]),
 ("test", "leicester", N, (0, 0, 1, 1), [1632, 1633, 1636]),
]


def main():
    idx = json.loads((OUT / "frame_index.json").read_text())
    for s in ("train", "val", "test"):
        shutil.rmtree(OUT / s, ignore_errors=True)
        for c in (F, N):
            (OUT / s / c).mkdir(parents=True)
    where, st, man = {}, Counter(), []
    for sp, place, c, (l, t, r, b), nums in L:
        assert where.setdefault(place, sp) == sp, place
        for n in nums:
            v, f = idx[n]
            im = Image.open(FR / v / f).convert("RGB")
            w, h = im.size
            im = im.crop((int(l * w), int(t * h), int(r * w), int(b * h)))
            im.thumbnail((640, 640))
            p = OUT / sp / c / f"up7_{place}_{n:04d}.jpg"
            im.save(p, quality=92)
            st[sp, c] += 1
            man.append({"file": p.relative_to(OUT).as_posix(), "place": place, "video": v, "frame": n})
    (OUT / "labels.json").write_text(json.dumps(man, indent=1))
    print({f"{a}/{b}": n for (a, b), n in st.items()}, "| places", {s: sum(x == s for x in where.values()) for s in ("train", "val", "test")})


if __name__ == "__main__":
    main()
