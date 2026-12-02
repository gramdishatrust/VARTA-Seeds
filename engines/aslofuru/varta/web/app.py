"""A local web front end for the recommender.

Deliberately built on the Python standard library alone. The design
commitments from the proposal are the reason:

  * no registration, and no account to create
  * no orchard location leaves the machine -- the server binds to loopback
    and there is no outbound request anywhere in this file. `--lan` opts out
    of the first half of that, binding every interface so others on the same
    network can reach it; it says so on startup
  * every recommendation shows where its facts came from

Run:  python -m varta.web.app        then open http://127.0.0.1:8000
"""

from __future__ import annotations

import json
import sys
import webbrowser
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from varta import site  # noqa: E402
from varta import alerts  # noqa: E402
from varta.web import mapsvg, portal  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"
GAZ = Path(__file__).resolve().parents[3] / "data" / "boundaries" / "gazetteer.json"


@lru_cache(maxsize=1)
def gazetteer() -> dict:
    return json.loads(GAZ.read_text(encoding="utf-8")) if GAZ.exists() else {}

#: Places a user can pick without knowing coordinates.
#: `exact` marks a coordinate taken from a published table; everything else is
#: an approximate town centroid chosen by us, and the UI says so.
PLACES = [
    ("Shalimar, Srinagar (SKUAST-K)", 34.1333, 74.8833, False),
    ("Pahnoo, Shopian (AARC)", 33.7167, 74.8167, False),
    ("Bhaderwah, Doda", 32.9833, 75.7167, True),
    ("Qaimoh, Kulgam", 33.6450, 75.0330, False),
    ("Kadder, Kulgam", 33.6900, 75.0100, False),
    ("Manzgam, Kulgam", 33.6100, 75.1300, False),
    ("Anantnag", 33.7311, 75.1487, False),
    ("Baramulla", 34.2090, 74.3430, False),
    ("Sopore", 34.2870, 74.4730, False),
    ("Pulwama", 33.8716, 74.8994, False),
    ("Budgam", 34.0170, 74.7200, False),
    ("Ganderbal", 34.2260, 74.7750, False),
    ("Kupwara", 34.5260, 74.2550, False),
    ("Bandipora", 34.4180, 74.6430, False),
]

@lru_cache(maxsize=1)
def candidates() -> tuple[list[str], list[str]]:
    """Every plant the catalogue describes, and nothing else.

    The earlier version also offered names that only the research corpus
    mentioned, which meant a grower could pick one and be told nothing about
    it. If the catalogue has no record, we have no answer to give.
    """
    cat = portal.catalogue_names()
    return cat["cultivars"], cat["rootstocks"]


@lru_cache(maxsize=512)
def context(lat: float, lon: float, name: str = ""):
    return site.sample_site(lat, lon, name)


def plant_json(kind: str, name: str, ctx, chill: dict, su=None,
               limits: list | None = None) -> dict:
    """One plant, answered entirely from the catalogue JSONs.

    No research-paper ledger. Every line is a stored value plus the rule that
    was applied to it, and both name the JSON file they live in and the
    document and page behind them.
    """
    f = portal.fit(kind, name, ctx, chill, su, limits)
    out = {"candidate": name, **f,
           "cols": portal.table_cols(kind, name),
           "props": portal.properties(kind, name),
           "facts": portal.plant_facts(kind, name),
           "diseases": portal.diseases_for(kind, name)}
    if kind == "cultivars":
        out["pollination"] = portal.pollination(name)
    else:
        out["systems"] = portal.planting_systems(name)
    return out


def site_json(ctx, su, alt=None) -> dict:
    def r(v, nd=1):
        return None if v is None else round(v, nd)
    return {
        "name": ctx.name, "lat": ctx.lat, "lon": ctx.lon,
        "elevation_m": r(ctx.elevation_m, 0),
        "slope_deg": r(ctx.slope_deg),
        "aspect_deg": r(ctx.aspect_deg, 0),
        "mean_annual_temp_c": r(ctx.mean_annual_temp_c),
        "annual_rainfall_mm": r(ctx.annual_rainfall_mm, 0),
        "land_cover": ctx.lulc_label or None,
        "soil_ph": r(ctx.soil_ph),
        "ls": None if su.score is None else round(su.score, 2),
        "label": su.label,
        "classes": su.classes,
        "inferred": su.inferred_factors,
        "missing": su.missing_factors,
        "weight_evaluated": round(su.weight_evaluated, 2),
        "chill_hours": None if ctx.chill_hours is None else round(ctx.chill_hours),
        "chill_hours_high": (None if ctx.chill_hours_high is None
                             else round(ctx.chill_hours_high)),
        # The published weighting, kept alongside so the headline can always
        # be checked against the reproducible baseline.
        "published_ls": None if alt is None or alt.score is None
                        else round(alt.score, 2),
        "published_label": None if alt is None else alt.label,
        "agree": None if alt is None or alt.score is None or su.score is None
                 else alt.label == su.label,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "VARTA/1.0"

    def log_message(self, fmt, *args):        # quiet console
        pass

    def _send(self, body: bytes, ctype: str, code: int = 200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(json.dumps(obj).encode("utf-8"),
                   "application/json; charset=utf-8", code)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)

        if u.path in ("/", "/index.html"):
            return self._send((STATIC / "index.html").read_bytes(),
                              "text/html; charset=utf-8")

        if u.path == "/api/gazetteer":
            g = gazetteer()
            if not g:
                return self._json({"error": "gazetteer not built"}, 404)
            g = dict(g)
            g["map"] = mapsvg.districts_svg(tuple(sorted(g["districts"])))
            return self._json(g)

        if u.path == "/api/places":
            cults, roots = candidates()
            return self._json({
                "places": [{"name": n, "lat": la, "lon": lo, "exact": ex}
                           for n, la, lo, ex in PLACES],
                "cultivars": cults,
                "rootstocks": roots,
                "catalogue": portal.catalogue_stats(),
            })

        if u.path == "/api/norms":
            return self._json({
                "systems": portal.planting_systems(),
                "crop_load": portal.crop_load(),
                "irrigation": portal.irrigation(),
            })

        if u.path == "/api/report":
            try:
                lat = float(q["lat"][0])
                lon = float(q["lon"][0])
            except (KeyError, ValueError):
                return self._json({"error": "lat and lon required"}, 400)
            name = q.get("name", [""])[0]
            ctx = context(lat, lon, name)
            # Two scorings. The headline one scores measured chill directly;
            # the published one is kept beside it so a reader can see what
            # the source study's own weights would have said, and the page
            # flags it when the two land in different classes.
            su = site.score_site(ctx, site.WEIGHTS_CHILL)
            published = site.score_site(ctx)
            chill = portal.chill_at(lat, lon)
            limits = portal.hard_limits(ctx, chill)
            cults, roots = candidates()
            return self._json({
                "site": site_json(ctx, su, published),
                "chill": chill,
                "limits": limits,
                "verdict": portal.verdict(su, limits),
                "cultivars": [plant_json("cultivars", c, ctx, chill,
                                         su, limits) for c in cults],
                "rootstocks": [plant_json("rootstocks", r, ctx, chill,
                                          su, limits) for r in roots],
            })

        if u.path == "/api/alerts":
            # The one endpoint that reaches outside this machine. It asks the
            # forecast provider for the next few days at a point and returns
            # only what crosses a published limit. If the provider is
            # unreachable it says so rather than returning an empty list,
            # because "no alerts" and "could not ask" are different answers.
            try:
                lat = float(q["lat"][0])
                lon = float(q["lon"][0])
            except (KeyError, ValueError):
                return self._json({"error": "lat and lon required"}, 400)
            try:
                days = max(1, min(14, int(q.get("days", ["7"])[0])))
            except ValueError:
                days = 7
            plot = alerts.Plot(id=q.get("id", ["adhoc"])[0],
                               name=q.get("name", ["This plot"])[0],
                               lat=lat, lon=lon,
                               cultivar=q.get("cultivar", [None])[0])
            # `from`/`to` replace the forecast with the provider's record of
            # what actually happened between those dates. It is how the rules
            # were checked, and it is the only way to see a bloom rule fire
            # outside bloom -- in November every one of them is correctly
            # silent. The response says which it is so the page can label it;
            # a replay must never be read as a forecast.
            start, end = q.get("from", [""])[0], q.get("to", [""])[0]
            replay = bool(start and end)
            try:
                forecast = (alerts.history(lat, lon, start, end) if replay
                            else alerts.forecast(lat, lon, days))
            except OSError as exc:
                return self._json({"error": "forecast unavailable",
                                   "detail": str(exc)}, 503)
            except (KeyError, ValueError) as exc:
                return self._json({"error": "could not read that date range",
                                   "detail": str(exc)}, 400)
            return self._json({
                "replay": {"from": start, "to": end} if replay else None,
                "plot": {"name": plot.name, "cultivar": plot.cultivar},
                "forecast": [{"on": d.on.isoformat(), "tmin_c": d.tmin_c,
                              "tmax_c": d.tmax_c, "rain_mm": d.rain_mm,
                              "code": d.code, "snow_cm": d.snow_cm,
                              "rain_only_mm": d.rain_only_mm}
                             for d in forecast],
                "stage": alerts.stage_calendar().get(
                    forecast[0].on.month) if forecast else None,
                "stage_source": alerts.calendar_source()[0],
                "stage_page": alerts.calendar_source()[1],
                "alerts": [a.as_dict() for a in alerts.evaluate(plot,
                                                                forecast)],
                "notes": alerts.check_plots([plot]),
            })

        self._json({"error": "not found"}, 404)


def lan_ip() -> str:
    """This machine's address on the local network.

    Opening a UDP socket toward a routable address is the standard way to ask
    the OS which interface it would use. Nothing is actually sent.
    """
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main(port: int = 8000, open_browser: bool = True, lan: bool = False):
    """Serve the portal.

    `lan` binds every interface instead of loopback, so other machines on the
    same network can open it. It is opt-in and it is announced on startup,
    because it breaks the commitment at the top of this file: on a shared
    network anyone who can reach this machine can enter a location and read
    the answer.
    """
    if not (site.DATA / "dem").exists():
        print(f"! raster stack not found under {site.DATA}\n"
              "  Site scoring will report 'could not read this location'.")
    c = portal.catalogue_stats()
    print(f"VARTA-Seeds  —  answers come from the catalogue JSONs")
    print(f"catalogue    —  {c['cultivars']} cultivars, "
          f"{c['rootstocks']} rootstocks, {c['diseases']} pests and diseases, "
          f"{c['evidence']} sourced facts, {c['norms']} official norms, "
          f"{c['systems']} planting layouts")
    print(f"chill        —  {'computed surface found' if (portal.OUTPUTS / 'chill_historical_fayaz_0.50.tif').exists() else 'NOT FOUND -- run script 21'}")
    host = "0.0.0.0" if lan else "127.0.0.1"
    print(f"open  http://127.0.0.1:{port}")
    if lan:
        print(f"      http://{lan_ip()}:{port}   "
              "(from any machine on this network)")
        print("!     bound to every interface. Anyone who can reach this "
              "machine can use it.")
    else:
        print("data stays on this machine; Ctrl+C to stop")
    print()
    if open_browser:
        webbrowser.open(f"http://127.0.0.1:{port}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    main(int(args[0]) if args else 8000, lan="--lan" in sys.argv)
