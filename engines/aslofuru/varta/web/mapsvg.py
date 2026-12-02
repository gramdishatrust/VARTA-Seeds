"""Build an offline SVG outline of the apple districts.

A slippy map would need a tile server, which means an outbound request for
every pan and zoom. The project promises that nothing leaves the machine, so
the map is drawn from the district polygons we already hold and shipped as
plain SVG path data. It is not a substitute for a real basemap; it is enough
to point at a district and see where a village sits.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

BOUND = Path(__file__).resolve().parents[3] / "data" / "boundaries"

WIDTH, HEIGHT, PAD = 520.0, 470.0, 8.0
#: Drop vertices closer together than this (degrees). The outlines are drawn
#: at ~500 px wide, so sub-pixel detail is wasted bytes.
TOLERANCE = 0.004


def _rings(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"][0]]
    if geom["type"] == "MultiPolygon":
        return [p[0] for p in geom["coordinates"]]
    return []


def _simplify(ring, tol):
    out = [ring[0]]
    for x, y in ring[1:]:
        px, py = out[-1]
        if abs(x - px) > tol or abs(y - py) > tol:
            out.append((x, y))
    if len(out) < 4:
        return ring
    out.append(out[0])
    return out


@lru_cache(maxsize=1)
def districts_svg(names: tuple[str, ...]) -> dict:
    gj = json.loads((BOUND / "jk_districts.geojson").read_text(encoding="utf-8"))
    feats = [f for f in gj["features"]
             if f["properties"].get("NAME_2") in names]

    xs, ys = [], []
    for f in feats:
        for ring in _rings(f["geometry"]):
            for x, y in ring:
                xs.append(x)
                ys.append(y)
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    sx = (WIDTH - 2 * PAD) / (maxx - minx)
    sy = (HEIGHT - 2 * PAD) / (maxy - miny)
    s = min(sx, sy)
    ox = PAD + ((WIDTH - 2 * PAD) - (maxx - minx) * s) / 2
    oy = PAD + ((HEIGHT - 2 * PAD) - (maxy - miny) * s) / 2

    def project(lon, lat):
        return (round(ox + (lon - minx) * s, 1),
                round(oy + (maxy - lat) * s, 1))       # y flips

    out = []
    for f in feats:
        d = []
        for ring in _rings(f["geometry"]):
            pts = _simplify([tuple(p) for p in ring], TOLERANCE)
            d.append("M" + "L".join(
                f"{a},{b}" for a, b in (project(x, y) for x, y in pts)) + "Z")
        out.append({"name": f["properties"]["NAME_2"], "d": "".join(d)})

    return {
        "width": WIDTH, "height": HEIGHT,
        "districts": sorted(out, key=lambda r: r["name"]),
        #: The client needs these to place a marker for any lat/lon.
        "proj": {"minx": minx, "maxy": maxy, "scale": s, "ox": ox, "oy": oy},
    }
