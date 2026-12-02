"""Build a District -> Tehsil -> Village gazetteer for the apple districts.

Two sources, neither of them sufficient alone:

* **GADM 4.1 admin-2** gives the district polygons. We use these rather than
  GeoNames' own admin codes so that district names match the rest of the
  project (and its crosswalk).
* **GeoNames** gives tehsils (ADM3) and settlements (PPL) as points. GADM's
  level 3 for J&K is unusable -- every unit is literally named "n.a.(7)".

Membership is decided by point-in-polygon against the district polygons, not
by GeoNames' admin1 code, which is unreliable here. Villages attach to their
tehsil by GeoNames' admin3 code where one exists, and to the nearest tehsil in
the same district otherwise -- the fallback is recorded per village so the UI
can say which is which.

Output: data/boundaries/gazetteer.json
"""
from __future__ import annotations

import io
import json
import math
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import geopandas as gpd  # noqa: E402
from shapely.geometry import Point  # noqa: E402
from shapely.strtree import STRtree  # noqa: E402

BOUND = ROOT.parent / "data" / "boundaries"
OUT = BOUND / "gazetteer.json"

#: Apple-growing districts: the ten Valley districts plus the Chenab valley,
#: where the Ambri trial sites sit. Ladakh is excluded.
APPLE_DISTRICTS = {
    "Anantnag", "Badgam", "Bandipore", "Baramulla", "Ganderbal", "Kulgam",
    "Kupwara", "Pulwama", "Shupiyan", "Srinagar",
    "Doda", "Kishtwar", "Ramban",
}

#: Settlement feature codes worth offering. PPLX (section of a place) and PPLQ
#: (abandoned) are dropped -- they clutter the list without adding a site.
KEEP = {"PPL", "PPLA", "PPLA2", "PPLA3", "PPLA4", "PPLG", "PPLL", "PPLS"}


def haversine(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def main() -> int:
    districts = gpd.read_file(BOUND / "jk_districts.geojson")
    districts = districts[districts["NAME_2"].isin(APPLE_DISTRICTS)]
    geoms = list(districts.geometry)
    names = list(districts["NAME_2"])
    tree = STRtree(geoms)
    print(f"{len(geoms)} apple districts loaded")

    def district_of(lat, lon):
        p = Point(lon, lat)
        for i in tree.query(p):
            if geoms[i].contains(p):
                return names[i]
        return None

    tehsils, villages = [], []
    with zipfile.ZipFile(BOUND / "IN.zip").open("IN.txt") as fh:
        for line in io.TextIOWrapper(fh, encoding="utf-8"):
            f = line.rstrip("\n").split("\t")
            if len(f) < 15:
                continue
            code, feat = f[6], f[7]
            if not (feat == "ADM3" or (code == "P" and feat in KEEP)):
                continue
            lat, lon = float(f[4]), float(f[5])
            if not (32.2 <= lat <= 35.0 and 73.5 <= lon <= 76.5):
                continue                       # cheap bbox before the polygon test
            d = district_of(lat, lon)
            if d is None:
                continue
            rec = {"name": f[1], "lat": round(lat, 5), "lon": round(lon, 5),
                   "district": d, "adm3": f[12]}
            (tehsils if feat == "ADM3" else villages).append(rec)

    print(f"{len(tehsils)} tehsils, {len(villages)} settlements inside them")

    by_code = {t["adm3"]: t for t in tehsils if t["adm3"]}
    by_district = defaultdict(list)
    for t in tehsils:
        by_district[t["district"]].append(t)

    exact = nearest = orphan = 0
    for v in villages:
        t = by_code.get(v["adm3"])
        if t and t["district"] == v["district"]:
            v["tehsil"], v["approx"] = t["name"], False
            exact += 1
            continue
        pool = by_district.get(v["district"], [])
        if not pool:
            v["tehsil"], v["approx"] = None, True
            orphan += 1
            continue
        best = min(pool, key=lambda t: haversine((v["lat"], v["lon"]),
                                                 (t["lat"], t["lon"])))
        v["tehsil"], v["approx"] = best["name"], True
        nearest += 1

    print(f"  tehsil by admin code : {exact}")
    print(f"  tehsil by nearest    : {nearest}  (flagged approximate)")
    print(f"  no tehsil available  : {orphan}")

    tree_out = defaultdict(lambda: defaultdict(list))
    for v in villages:
        if v["tehsil"] is None:
            continue
        tree_out[v["district"]][v["tehsil"]].append(
            {"n": v["name"], "lat": v["lat"], "lon": v["lon"],
             "a": 1 if v["approx"] else 0})

    payload = {
        "districts": {
            d: {"tehsils": {t: sorted(vs, key=lambda x: x["n"])
                            for t, vs in sorted(ts.items())},
                "centre": None}
            for d, ts in sorted(tree_out.items())
        },
        "tehsil_points": {t["name"]: {"lat": t["lat"], "lon": t["lon"],
                                      "district": t["district"]}
                          for t in tehsils},
        "counts": {"districts": len(tree_out),
                   "tehsils": sum(len(v["tehsils"]) for v in
                                  ({"tehsils": ts} for ts in tree_out.values())),
                   "villages": sum(len(vs) for ts in tree_out.values()
                                   for vs in ts.values())},
    }
    for d, poly in zip(names, geoms):
        if d in payload["districts"]:
            c = poly.centroid
            payload["districts"][d]["centre"] = [round(c.y, 5), round(c.x, 5)]

    OUT.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    c = payload["counts"]
    print(f"\nwrote {OUT.name}  ({OUT.stat().st_size/1024:.0f} KB)")
    print(f"  {c['districts']} districts, {c['tehsils']} tehsils, "
          f"{c['villages']} villages")
    for d, v in payload["districts"].items():
        nv = sum(len(x) for x in v["tehsils"].values())
        print(f"    {d:<12} {len(v['tehsils']):>3} tehsils  {nv:>5} villages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
