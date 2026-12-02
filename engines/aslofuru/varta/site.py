"""Site layer: sample the raster stack at a point and score it.

This implements Maheen & Romshoo (2025) weighted overlay, LS = sum(Wi * Xi),
against the rasters in ../data. Two things are done differently from a plain
replication, both deliberate:

1. **Every threshold records whether the source actually stated it.** The
   paper publishes class breaks for some factors and only class *percentages*
   for others (slope classes 3 and 4, elevation classes 2 and 3). Those gaps
   are filled with explicit, flagged assumptions rather than quietly invented
   numbers -- `SuitabilityRule.stated` is False for them and
   `SiteSuitability.inferred_factors` lists them in every result.

2. **The inputs are not the paper's inputs.** Maheen used SRTM and WorldClim
   at ~4.6 km; this uses Copernicus GLO-30 and CHELSA at ~925 m. The climate
   layer carries the second-highest weight (0.25) and was the paper's least
   resolved input, so the substitution is the point, not an accident. It also
   means any disagreement with the published map is partly a data difference,
   which `provenance` records.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import rasterio

DATA = Path(__file__).resolve().parents[2] / "data"

#: Maheen & Romshoo (2025), Table: AHP weights, lambda_max 7.30, CI 0.050,
#: CR 0.0379. These are the paper's published values and sum to 1.00.
WEIGHTS: dict[str, float] = {
    "elevation": 0.34,
    "temperature": 0.25,
    "slope": 0.13,
    "lulc": 0.13,
    "rainfall": 0.06,
    "aspect": 0.06,
    "soil_texture": 0.03,
}

#: Chilling hours as a weighted factor, with the weight taken FROM elevation
#: rather than invented. Maheen & Romshoo justify elevation's 0.34 -- the
#: heaviest in their model -- by chilling itself (p14: "altitudes between
#: 1601 and 1900 m being optimal due to their provision of necessary chilling
#: hours for dormancy breaking"). Elevation is a proxy for chill. We measure
#: chill directly at 230 m, so a share of elevation's weight belongs to the
#: thing it was standing in for; elevation keeps the rest, because it also
#: explains the frost limit above 2,700 m, which chill does not.
#:
#: The share is a judgement. Script 27 sweeps it from 0 to 100% over the whole
#: valley: at this 50/50 split 24.0% of valley cells change class, so the
#: choice is load-bearing and has to be reported, not assumed.
CHILL_SPLIT = 0.5

WEIGHTS_CHILL: dict[str, float] = dict(WEIGHTS) | {
    "elevation": WEIGHTS["elevation"] * (1 - CHILL_SPLIT),
    "chill": WEIGHTS["elevation"] * CHILL_SPLIT,
}

#: Where the winter-chill surface lives. Measured conditions only; see
#: portal.CHILL_RUNS for why the projections are not read.
CHILL_TIFS = [
    Path(__file__).resolve().parents[1] / "outputs" / n
    for n in ("chill_historical_fayaz_0.50.tif",
              "chill_historical_chelsa_0.42.tif")
]

#: ESA WorldCover class codes -> Maheen LULC suitability class.
#: Maheen classified Landsat into 13 classes including "existing horticulture",
#: which WorldCover cannot distinguish from other tree cover. Orchards
#: therefore cannot score 1 here; the best a tree-covered pixel can do is 3.
WORLDCOVER_CLASS = {
    10: (3, "tree cover"), 20: (3, "shrubland"), 30: (4, "grassland"),
    40: (2, "cropland"), 50: (4, "built-up"), 60: (3, "bare/sparse"),
    70: (4, "snow and ice"), 80: (4, "water"), 90: (4, "herbaceous wetland"),
    95: (4, "mangroves"), 100: (4, "moss and lichen"),
}


@dataclass(frozen=True)
class SuitabilityRule:
    factor: str
    stated: bool          # did the paper publish this break, or is it inferred?
    note: str = ""


def _cls_elevation(m: float | None) -> tuple[int | None, bool]:
    if m is None:
        return None, True
    if 1601 <= m <= 1900:
        return 1, True          # stated: meets the <7 C chilling need
    if m > 2700:
        return 4, True          # stated: frost
    # The paper gives no break for classes 2 and 3. Inferred: the band just
    # outside the optimum is "suitable", and the rest below the frost limit is
    # "least suitable".
    if 1400 <= m < 1601 or 1900 < m <= 2100:
        return 2, False
    return 3, False


def _cls_temperature(c: float | None) -> tuple[int | None, bool]:
    if c is None:
        return None, True
    if 11.6 <= c <= 15:
        return 1, True
    if 9.6 <= c < 11.6:
        return 2, True
    if 6.5 <= c < 9.6:
        return 3, True
    return 4, True              # < 6.5 C: incomplete dormancy, non-blooming


def _cls_slope(deg: float | None) -> tuple[int | None, bool]:
    if deg is None:
        return None, True
    if deg < 10:
        return 1, True
    if deg <= 20:
        return 2, True
    # Classes 3 and 4 are reported only as "21%" each, with no break. Inferred.
    return (3, False) if deg <= 30 else (4, False)


def _cls_rainfall(mm: float | None) -> tuple[int | None, bool]:
    if mm is None:
        return None, True
    if 900 <= mm <= 1150:
        return 1, True
    if 1151 <= mm <= 1250:
        return 2, True
    if 1251 <= mm <= 1350:
        return 3, True
    return 4, True              # < 900 or > 1350 mm


def _cls_aspect(deg: float | None) -> tuple[int | None, bool]:
    """Maheen: east best; north and southeast suitable; west/southwest least;
    N/NE/NW not suitable. The paper's own listing puts 'north' in both class 2
    and class 4, which cannot both hold -- north is treated as class 4 here,
    consistent with the stated reason (insufficient sunlight)."""
    if deg is None:
        return None, True
    d = deg % 360
    if 67.5 <= d < 112.5:
        return 1, True                      # E
    if 112.5 <= d < 157.5:
        return 2, True                      # SE
    if 157.5 <= d < 247.5:
        return 3, True                      # S, SW
    if 247.5 <= d < 292.5:
        return 3, True                      # W
    return 4, True                          # N, NE, NW


def _cls_chill(hours: float | None) -> tuple[int | None, bool]:
    """Only the 1,000-1,500 hour band is published (POP p12). The other three
    breaks are ours, and are reported as ours. Script 27 shows the valley-wide
    result is the same whichever way the 'more than required' band is read,
    so that choice is not carrying the finding."""
    if hours is None:
        return None, True
    if 1000 <= hours <= 1500:
        return 1, True
    if hours > 1500:
        return 2, False
    if hours >= 900:
        return 3, False
    return 4, False


def _cls_soil_texture(clay: float | None, sand: float | None,
                      silt: float | None) -> tuple[int | None, bool, str]:
    """Maheen: sandy clay loam / sandy loam / loam highly suitable; clay
    suitable; texture 'not a limiting factor in the valley'."""
    if None in (clay, sand, silt):
        return None, True, "unknown"
    name = _usda_texture(clay, sand, silt)
    if name in {"sandy clay loam", "sandy loam", "loam"}:
        return 1, True, name
    if name == "clay":
        return 2, True, name
    # The paper gives no class for the remaining textures and calls texture
    # non-limiting, so everything else is treated as 'suitable'. Inferred.
    return 2, False, name


def _usda_texture(clay: float, sand: float, silt: float) -> str:
    """USDA textural triangle, standard boundaries."""
    if clay >= 40 and sand <= 45 and silt < 40:
        return "clay"
    if clay >= 35 and sand > 45:
        return "sandy clay"
    if clay >= 40 and silt >= 40:
        return "silty clay"
    if 27 <= clay < 40 and 20 < sand <= 45:
        return "clay loam"
    if 27 <= clay < 40 and sand <= 20:
        return "silty clay loam"
    if 20 <= clay < 35 and sand > 45 and silt < 28:
        return "sandy clay loam"
    if clay < 27 and silt >= 50 and (clay >= 12 or silt < 80):
        return "silt loam"
    if silt >= 80 and clay < 12:
        return "silt"
    if 7 <= clay <= 27 and 28 <= silt < 50 and sand <= 52:
        return "loam"
    if sand >= 85 and (silt + 1.5 * clay) < 15:
        return "sand"
    if sand >= 70 and (silt + 1.5 * clay) >= 15:
        return "loamy sand"
    return "sandy loam"


@dataclass
class SiteContext:
    """What the rasters say about one point. Any field may be None -- outside
    tile coverage, or a nodata pixel. Nothing is guessed to fill a gap."""

    lat: float
    lon: float
    name: str = ""
    elevation_m: float | None = None
    slope_deg: float | None = None
    aspect_deg: float | None = None
    mean_annual_temp_c: float | None = None
    annual_rainfall_mm: float | None = None
    lulc_code: int | None = None
    lulc_label: str = ""
    soil_ph: float | None = None
    clay_pct: float | None = None
    sand_pct: float | None = None
    silt_pct: float | None = None
    soc_g_kg: float | None = None
    #: Chilling hours between 0 and 7.2 C, 1 Oct - 28 Feb, computed by us.
    #: Two published lapse rates disagree, so both are kept rather than one
    #: being picked; `chill_hours` is the lower and more cautious of the two.
    chill_hours: float | None = None
    chill_hours_high: float | None = None
    missing: list[str] = field(default_factory=list)

    def summary(self) -> str:
        def f(v, unit="", nd=1):
            return "n/a" if v is None else f"{v:.{nd}f}{unit}"
        head = f"{self.name or 'site'} ({self.lat:.4f}, {self.lon:.4f})"
        return (f"{head}\n"
                f"  elevation {f(self.elevation_m,' m',0)}   "
                f"slope {f(self.slope_deg,' deg')}   "
                f"aspect {f(self.aspect_deg,' deg',0)}\n"
                f"  mean annual temp {f(self.mean_annual_temp_c,' C')}   "
                f"rainfall {f(self.annual_rainfall_mm,' mm',0)}\n"
                f"  land cover {self.lulc_label or 'n/a'}   "
                f"soil pH {f(self.soil_ph)}   "
                f"texture clay {f(self.clay_pct,'%')} sand {f(self.sand_pct,'%')} "
                f"silt {f(self.silt_pct,'%')}")


@dataclass
class SiteSuitability:
    site: SiteContext
    classes: dict[str, int] = field(default_factory=dict)
    inferred_factors: list[str] = field(default_factory=list)
    missing_factors: list[str] = field(default_factory=list)
    weights: dict[str, float] = field(default_factory=lambda: dict(WEIGHTS))

    @property
    def score(self) -> float | None:
        """LS = sum(Wi * Xi) over the factors that could be evaluated,
        renormalised by the weight actually used. Lower is better (1 = highly
        suitable, 4 = not suitable), following the paper's own coding."""
        used = sum(self.weights[f] for f in self.classes)
        if used == 0:
            return None
        return sum(self.weights[f] * x
                   for f, x in self.classes.items()) / used

    @property
    def weight_evaluated(self) -> float:
        return sum(self.weights[f] for f in self.classes)

    @property
    def label(self) -> str:
        s = self.score
        if s is None:
            return "unscored"
        return ("highly suitable" if s < 1.5 else "suitable" if s < 2.5
                else "least suitable" if s < 3.5 else "not suitable")

    def explain(self) -> str:
        lines = [self.site.summary(), ""]
        if self.score is None:
            lines.append("  LS: unscored -- no factor could be evaluated.")
        else:
            lines.append(f"  LS = {self.score:.2f} -> {self.label.upper()}   "
                         f"({self.weight_evaluated:.0%} of AHP weight evaluated)")
        for f, w in sorted(self.weights.items(), key=lambda kv: -kv[1]):
            if f in self.classes:
                mark = " *inferred break*" if f in self.inferred_factors else ""
                lines.append(f"    {w:.2f}  {f:<13} class {self.classes[f]}{mark}")
            else:
                lines.append(f"    {w:.2f}  {f:<13} NOT EVALUATED (no data)")
        if self.inferred_factors:
            lines.append("  ! classes marked *inferred break* use a threshold the "
                         "source paper did not publish -- see site.py")
        return "\n".join(lines)


# --- raster access ---------------------------------------------------------

def _sample(path: Path, lon: float, lat: float,
            zero_is_nodata: bool = False) -> float | None:
    """Sample one pixel. `zero_is_nodata` is required for SoilGrids: those
    rasters declare no nodata value and use 0 instead (4.3% of the pH tile),
    which reads back as a pH of 0.0 -- physically impossible and, left
    unhandled, it silently scored a site on a fabricated texture."""
    try:
        with rasterio.open(path) as src:
            b = src.bounds
            if not (b.left <= lon <= b.right and b.bottom <= lat <= b.top):
                return None
            v = next(src.sample([(lon, lat)]))[0]
            if src.nodata is not None and v == src.nodata:
                return None
            if zero_is_nodata and v == 0:
                return None
            return float(v)
    except Exception:
        return None


def _sample_any(paths, lon: float, lat: float) -> float | None:
    for p in paths:
        v = _sample(p, lon, lat)
        if v is not None:
            return v
    return None


def _dem_tile(lat: float, lon: float) -> Path | None:
    name = (f"Copernicus_DSM_COG_10_N{int(math.floor(lat)):02d}_00_"
            f"E{int(math.floor(lon)):03d}_00_DEM.tif")
    p = DATA / "dem" / name
    return p if p.exists() else None


def _slope_aspect(lat: float, lon: float) -> tuple[float | None, float | None]:
    """Horn's method on a 3x3 window, with the x-spacing corrected for
    latitude. Without the cos(lat) correction, slope is understated by ~17% at
    34 N -- a 1 degree cell of longitude is only 0.83 of a degree of latitude
    in ground distance here."""
    tile = _dem_tile(lat, lon)
    if tile is None:
        return None, None
    try:
        with rasterio.open(tile) as src:
            row, col = src.index(lon, lat)
            if not (1 <= row < src.height - 1 and 1 <= col < src.width - 1):
                return None, None
            win = rasterio.windows.Window(col - 1, row - 1, 3, 3)
            z = src.read(1, window=win).astype("float64")
            if z.shape != (3, 3):
                return None, None
            deg_y = abs(src.transform.e)
            deg_x = abs(src.transform.a)
    except Exception:
        return None, None

    m_per_deg_lat = 111_320.0
    yres = deg_y * m_per_deg_lat
    xres = deg_x * m_per_deg_lat * math.cos(math.radians(lat))

    dzdx = ((z[0, 2] + 2 * z[1, 2] + z[2, 2]) -
            (z[0, 0] + 2 * z[1, 0] + z[2, 0])) / (8 * xres)
    dzdy = ((z[2, 0] + 2 * z[2, 1] + z[2, 2]) -
            (z[0, 0] + 2 * z[0, 1] + z[0, 2])) / (8 * yres)

    slope = math.degrees(math.atan(math.hypot(dzdx, dzdy)))
    aspect = math.degrees(math.atan2(dzdy, -dzdx))
    aspect = (90.0 - aspect) % 360.0
    return slope, aspect


def sample_site(lat: float, lon: float, name: str = "") -> SiteContext:
    ctx = SiteContext(lat=lat, lon=lon, name=name)

    tile = _dem_tile(lat, lon)
    ctx.elevation_m = _sample(tile, lon, lat) if tile else None
    ctx.slope_deg, ctx.aspect_deg = _slope_aspect(lat, lon)

    ch = DATA / "climate_chelsa"
    bio1 = _sample(ch / "CHELSA_bio1_1981-2010_V.2.1.tif", lon, lat)
    bio12 = _sample(ch / "CHELSA_bio12_1981-2010_V.2.1.tif", lon, lat)
    #: CHELSA V2.1 scaling: temperature * 0.1 then -273.15 K; precip * 0.1 mm.
    ctx.mean_annual_temp_c = None if bio1 is None else bio1 * 0.1 - 273.15
    ctx.annual_rainfall_mm = None if bio12 is None else bio12 * 0.1

    #: Our own chill surface. Two published lapse rates disagree by about 35
    #: hours; both are kept, and the lower one is what gets scored, so the
    #: reading errs toward crediting a site with less chill than it may have.
    hours = [v for v in (_sample(t, lon, lat) for t in CHILL_TIFS)
             if v is not None]
    if hours:
        ctx.chill_hours = min(hours)
        ctx.chill_hours_high = max(hours)

    lulc = _sample_any(sorted((DATA / "lulc").glob("*.tif")), lon, lat)
    if lulc is not None and int(lulc) in WORLDCOVER_CLASS:
        ctx.lulc_code = int(lulc)
        ctx.lulc_label = WORLDCOVER_CLASS[ctx.lulc_code][1]

    soil = DATA / "soil"
    #: SoilGrids ships scaled integers: pH x10, texture fractions g/kg, SOC dg/kg.
    ph = _sample(soil / "phh2o_0-5cm_mean.tif", lon, lat, zero_is_nodata=True)
    ctx.soil_ph = None if ph is None else ph / 10.0
    for attr, fname in (("clay_pct", "clay_0-5cm_mean.tif"),
                        ("sand_pct", "sand_0-5cm_mean.tif"),
                        ("silt_pct", "silt_0-5cm_mean.tif")):
        v = _sample(soil / fname, lon, lat, zero_is_nodata=True)
        setattr(ctx, attr, None if v is None else v / 10.0)
    soc = _sample(soil / "soc_0-5cm_mean.tif", lon, lat, zero_is_nodata=True)
    ctx.soc_g_kg = None if soc is None else soc / 10.0

    ctx.missing = [k for k, v in (
        ("elevation", ctx.elevation_m), ("slope", ctx.slope_deg),
        ("aspect", ctx.aspect_deg), ("temperature", ctx.mean_annual_temp_c),
        ("rainfall", ctx.annual_rainfall_mm), ("lulc", ctx.lulc_code),
        ("soil", ctx.clay_pct)) if v is None]
    return ctx


def score_site(ctx: SiteContext,
               weights: dict[str, float] | None = None) -> SiteSuitability:
    """Score one point. `weights` defaults to the published vector, so the
    baseline stays exactly reproducible; pass WEIGHTS_CHILL for the version
    that scores measured chill directly."""
    w = dict(weights or WEIGHTS)
    out = SiteSuitability(site=ctx, weights=w)
    checks = [
        ("elevation", *_cls_elevation(ctx.elevation_m)),
        ("temperature", *_cls_temperature(ctx.mean_annual_temp_c)),
        ("slope", *_cls_slope(ctx.slope_deg)),
        ("rainfall", *_cls_rainfall(ctx.annual_rainfall_mm)),
        ("aspect", *_cls_aspect(ctx.aspect_deg)),
    ]
    tex_cls, tex_stated, _ = _cls_soil_texture(ctx.clay_pct, ctx.sand_pct, ctx.silt_pct)
    checks.append(("soil_texture", tex_cls, tex_stated))
    if ctx.lulc_code is not None:
        checks.append(("lulc", WORLDCOVER_CLASS[ctx.lulc_code][0], False))
    else:
        checks.append(("lulc", None, True))
    if "chill" in w:
        checks.append(("chill", *_cls_chill(ctx.chill_hours)))

    for factor, cls, stated in checks:
        if cls is None:
            out.missing_factors.append(factor)
            continue
        out.classes[factor] = cls
        if not stated:
            out.inferred_factors.append(factor)
    return out
