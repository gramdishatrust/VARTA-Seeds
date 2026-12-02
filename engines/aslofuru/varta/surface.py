"""Valley-wide suitability surfaces, and what happens when experts disagree.

The two published AHP studies for this valley use the same method family on
the same crop and reach nearly opposite conclusions about which factors
matter. Maheen & Romshoo put 39% of the biophysical weight on elevation and 3%
on soil texture; Lone et al. (spatialised by Fayaz et al.) put 6% on elevation
and 26% on soil texture. Neither weight set has ever been tested against
measured orchard performance.

This module maps both over the same grid, using the *same* reclassification
rules, so the only thing that differs is the weight vector. That isolates
weight disagreement from threshold disagreement -- if the two maps diverge,
it is because the experts disagree, not because the class breaks differ.

It also does what neither paper does: a Monte Carlo perturbation of the
weights, to ask how much of the published class split survives the weights
being slightly wrong. An AHP map reported without that is a point estimate
presented as a finding.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject

from . import site

DATA = site.DATA

#: Kashmir Valley plus the Doda/Kishtwar Ambri sites.
VALLEY_BBOX = (73.9, 33.2, 75.8, 34.8)      # W, S, E, N

FACTORS = ("elevation", "temperature", "slope", "rainfall", "aspect",
           "soil_texture")

#: Maheen & Romshoo (2025), renormalised over the six factors we can map
#: (their LULC weight of 0.13 is dropped because ESA WorldCover cannot
#: reproduce their "existing horticulture" class -- see site.py).
MAHEEN_RAW = {"elevation": 0.34, "temperature": 0.25, "slope": 0.13,
              "rainfall": 0.06, "aspect": 0.06, "soil_texture": 0.03}

#: Lone et al. (2023) overall sub-criterion weights, as spatialised by Fayaz
#: et al. (2025) -- who adopted Lone's matrices unchanged. Percentages of the
#: FULL hierarchy: temperature 5.5, rainfall 3.7, slope 6.0, aspect 2.6,
#: altitude 1.5, soil texture 6.7. The remaining 74% sits on economic, social
#: and soil-chemistry criteria that have no raster here, so these six are
#: renormalised among themselves.
LONE_RAW = {"elevation": 1.5, "temperature": 5.5, "slope": 6.0,
            "rainfall": 3.7, "aspect": 2.6, "soil_texture": 6.7}

#: Dhami et al. (2012), J. Agrometeorology 14 -- apple and pear suitability in
#: Uttarakhand. A THIRD published Himalayan weight vector, and the only one of
#: the three that includes chill at all: chilling hours 35, average temperature
#: 30, precipitation distribution index 15, soil depth 10, pH 10.
#:
#: Two caveats before anyone quotes a three-way comparison:
#:   1. It is Uttarakhand, not Kashmir.
#:   2. Its weights are asserted -- no pairwise matrix, no consistency ratio,
#:      no elicitation described -- so it is weaker on method than either
#:      Kashmir study, even though its factor choice is better.
DHAMI_RAW = {"chilling_hours": 35.0, "temperature": 30.0,
             "rainfall": 15.0, "soil_depth": 10.0, "soil_ph": 10.0}


def dhami_mappable() -> dict:
    """What can and cannot be mapped from Dhami et al. (2012).

    We hold no chill raster, so chill cannot be mapped -- and chill is their
    largest weight. Mapping the remainder and renormalising would silently
    redistribute 55% of their model onto the factors they considered less
    important, then present the result as theirs. That is the same
    substitution this project exists to expose, so the three-way map
    comparison is REFUSED rather than faked, and this function returns the
    accounting instead.
    """
    have = {"temperature", "rainfall"}
    total = sum(DHAMI_RAW.values())
    return {
        "mappable": {k: v / total for k, v in DHAMI_RAW.items() if k in have},
        "unmappable": {k: v / total for k, v in DHAMI_RAW.items()
                       if k not in have},
        "weight_unmappable": sum(v for k, v in DHAMI_RAW.items()
                                 if k not in have) / total,
        "why": {
            "chilling_hours": "no chill raster -- needs the daily Tmin/Tmax "
                              "we do not have",
            "soil_depth": "SoilGrids supplies texture and pH, not depth",
            "soil_ph": "available, but Dhami pairs it with soil depth and "
                       "their joint contribution cannot be separated",
        },
    }


def _norm(d: dict[str, float]) -> dict[str, float]:
    t = sum(d.values())
    return {k: v / t for k, v in d.items()}


MAHEEN = _norm(MAHEEN_RAW)
LONE = _norm(LONE_RAW)


@dataclass
class Grid:
    transform: rasterio.Affine
    width: int
    height: int
    crs: str = "EPSG:4326"

    @property
    def shape(self) -> tuple[int, int]:
        return self.height, self.width

    def lonlat(self) -> tuple[np.ndarray, np.ndarray]:
        cols = np.arange(self.width) + 0.5
        rows = np.arange(self.height) + 0.5
        lon = self.transform.c + cols * self.transform.a
        lat = self.transform.f + rows * self.transform.e
        return lon, lat


def make_grid(res_deg: float = 0.0025, bbox=VALLEY_BBOX) -> Grid:
    """~0.0025 deg is about 230 m at this latitude."""
    w, s, e, n = bbox
    width = int(round((e - w) / res_deg))
    height = int(round((n - s) / res_deg))
    return Grid(rasterio.Affine(res_deg, 0, w, 0, -res_deg, n), width, height)


def _read_onto(paths: list[Path], grid: Grid, resampling=Resampling.bilinear,
               zero_is_nodata: bool = False) -> np.ndarray:
    """Mosaic and resample one or more rasters onto the common grid."""
    out = np.full(grid.shape, np.nan, dtype="float32")
    for p in paths:
        with rasterio.open(p) as src:
            buf = np.full(grid.shape, np.nan, dtype="float32")
            reproject(
                source=rasterio.band(src, 1),
                destination=buf,
                src_transform=src.transform, src_crs=src.crs,
                dst_transform=grid.transform, dst_crs=grid.crs,
                resampling=resampling,
                src_nodata=src.nodata, dst_nodata=np.nan,
            )
            if zero_is_nodata:
                buf[buf == 0] = np.nan
            out = np.where(np.isnan(out), buf, out)
    return out


def _slope_aspect(elev: np.ndarray, grid: Grid) -> tuple[np.ndarray, np.ndarray]:
    """Horn's method, vectorised, with x-spacing corrected for latitude."""
    _, lat = grid.lonlat()
    m_deg = 111_320.0
    yres = abs(grid.transform.e) * m_deg
    xres = (abs(grid.transform.a) * m_deg
            * np.cos(np.radians(lat))[:, None])

    z = elev
    pad = np.pad(z, 1, mode="edge")
    a, b, c = pad[:-2, :-2], pad[:-2, 1:-1], pad[:-2, 2:]
    d, _, f = pad[1:-1, :-2], pad[1:-1, 1:-1], pad[1:-1, 2:]
    g, h, i = pad[2:, :-2], pad[2:, 1:-1], pad[2:, 2:]

    dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * xres)
    dzdy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * yres)

    slope = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
    aspect = (90.0 - np.degrees(np.arctan2(dzdy, -dzdx))) % 360.0
    return slope, aspect


@dataclass
class LayerStack:
    grid: Grid
    elevation: np.ndarray
    slope: np.ndarray
    aspect: np.ndarray
    temperature: np.ndarray
    rainfall: np.ndarray
    clay: np.ndarray
    sand: np.ndarray
    silt: np.ndarray

    @property
    def valid(self) -> np.ndarray:
        return ~np.isnan(self.elevation)


def load_layers(grid: Grid, dem_dir: str = "dem") -> LayerStack:
    elev = _read_onto(sorted((DATA / dem_dir).glob("*.tif")), grid)
    slope, aspect = _slope_aspect(np.nan_to_num(elev, nan=0.0), grid)
    slope[np.isnan(elev)] = np.nan
    aspect[np.isnan(elev)] = np.nan

    ch = DATA / "climate_chelsa"
    temp = _read_onto([ch / "CHELSA_bio1_1981-2010_V.2.1.tif"], grid) * 0.1 - 273.15
    rain = _read_onto([ch / "CHELSA_bio12_1981-2010_V.2.1.tif"], grid) * 0.1

    soil = DATA / "soil"
    clay = _read_onto([soil / "clay_0-5cm_mean.tif"], grid, zero_is_nodata=True) / 10
    sand = _read_onto([soil / "sand_0-5cm_mean.tif"], grid, zero_is_nodata=True) / 10
    silt = _read_onto([soil / "silt_0-5cm_mean.tif"], grid, zero_is_nodata=True) / 10

    return LayerStack(grid, elev, slope, aspect, temp, rain, clay, sand, silt)


# --- classification (vectorised mirrors of site.py, same breaks) -----------

def _classify(stack: LayerStack) -> dict[str, np.ndarray]:
    """Crisp classes 1-4, using Maheen's published breaks throughout.

    Both weight vectors get the SAME classes on purpose: the experiment is
    about the weights, not the thresholds.
    """
    nan = np.nan
    e = stack.elevation
    elev = np.select(
        [np.isnan(e), (e >= 1601) & (e <= 1900), e > 2700,
         ((e >= 1400) & (e < 1601)) | ((e > 1900) & (e <= 2100))],
        [nan, 1.0, 4.0, 2.0], default=3.0)

    t = stack.temperature
    temp = np.select(
        [np.isnan(t), (t >= 11.6) & (t <= 15), (t >= 9.6) & (t < 11.6),
         (t >= 6.5) & (t < 9.6)],
        [nan, 1.0, 2.0, 3.0], default=4.0)

    s = stack.slope
    slope = np.select(
        [np.isnan(s), s < 10, s <= 20, s <= 30],
        [nan, 1.0, 2.0, 3.0], default=4.0)

    r = stack.rainfall
    rain = np.select(
        [np.isnan(r), (r >= 900) & (r <= 1150), (r > 1150) & (r <= 1250),
         (r > 1250) & (r <= 1350)],
        [nan, 1.0, 2.0, 3.0], default=4.0)

    a = stack.aspect
    asp = np.select(
        [np.isnan(a), (a >= 67.5) & (a < 112.5), (a >= 112.5) & (a < 157.5),
         ((a >= 157.5) & (a < 247.5)) | ((a >= 247.5) & (a < 292.5))],
        [nan, 1.0, 2.0, 3.0], default=4.0)

    clay, sand, silt = stack.clay, stack.sand, stack.silt
    good = ((clay >= 20) & (clay < 35) & (sand > 45) & (silt < 28)) | \
           ((clay >= 7) & (clay <= 27) & (silt >= 28) & (silt < 50) & (sand <= 52)) | \
           ((sand >= 70) & ((silt + 1.5 * clay) >= 15))
    tex = np.where(np.isnan(clay), nan, np.where(good, 1.0, 2.0))

    return {"elevation": elev, "temperature": temp, "slope": slope,
            "rainfall": rain, "aspect": asp, "soil_texture": tex}


def overlay(classes: dict[str, np.ndarray], weights: dict[str, float]) -> np.ndarray:
    """LS = sum(Wi * Xi), renormalised by the weight actually available at
    each pixel so a missing layer shrinks the denominator instead of being
    scored as average."""
    num = np.zeros_like(next(iter(classes.values())))
    den = np.zeros_like(num)
    for f, w in weights.items():
        x = classes[f]
        ok = ~np.isnan(x)
        num = np.where(ok, num + w * np.nan_to_num(x), num)
        den = np.where(ok, den + w, den)
    return np.where(den > 0, num / np.where(den == 0, 1, den), np.nan)


def to_class(ls: np.ndarray) -> np.ndarray:
    """Continuous LS -> the paper's four classes."""
    return np.select(
        [np.isnan(ls), ls < 1.5, ls < 2.5, ls < 3.5],
        [np.nan, 1.0, 2.0, 3.0], default=4.0)


@dataclass
class Comparison:
    grid: Grid
    ls_a: np.ndarray
    ls_b: np.ndarray
    label_a: str
    label_b: str
    stats: dict = field(default_factory=dict)

    @property
    def delta(self) -> np.ndarray:
        return self.ls_a - self.ls_b

    @property
    def class_a(self) -> np.ndarray:
        return to_class(self.ls_a)

    @property
    def class_b(self) -> np.ndarray:
        return to_class(self.ls_b)

    @property
    def disagreement(self) -> np.ndarray:
        """Absolute class difference. 0 = both vectors agree on the class."""
        d = np.abs(self.class_a - self.class_b)
        return d


def compare(stack: LayerStack, wa: dict, wb: dict,
            label_a: str, label_b: str) -> Comparison:
    cls = _classify(stack)
    return Comparison(stack.grid, overlay(cls, wa), overlay(cls, wb),
                      label_a, label_b)


def class_shares(cls: np.ndarray) -> dict[int, float]:
    valid = ~np.isnan(cls)
    n = valid.sum()
    if n == 0:
        return {}
    return {int(k): float((cls[valid] == k).sum()) / n for k in (1, 2, 3, 4)}


def monte_carlo(stack: LayerStack, weights: dict[str, float],
                sigma: float = 0.20, n: int = 200,
                seed: int = 7) -> dict:
    """Perturb the weights and see how much of the class split survives.

    AHP weights come from a 9-expert panel that resolved disagreement by
    discussion. Published as point estimates, they carry no interval. Sigma is
    a *relative* standard deviation applied multiplicatively -- 0.20 means a
    weight of 0.34 is drawn around 0.34 with a 20% spread, then the vector is
    renormalised. This is not a claim about the panel's real uncertainty; it
    is a robustness probe, and the sigma is stated so the reader can judge it.
    """
    rng = np.random.default_rng(seed)
    cls = _classify(stack)
    base = to_class(overlay(cls, weights))
    valid = ~np.isnan(base)

    shares = {k: [] for k in (1, 2, 3, 4)}
    flipped = np.zeros(base.shape, dtype="int32")
    for _ in range(n):
        w = {f: max(1e-6, v * (1 + rng.normal(0, sigma)))
             for f, v in weights.items()}
        w = _norm(w)
        c = to_class(overlay(cls, w))
        for k in shares:
            shares[k].append(float((c[valid] == k).sum()) / valid.sum())
        flipped += ((c != base) & valid).astype("int32")

    return {
        "sigma": sigma, "n": n,
        "share_mean": {k: float(np.mean(v)) for k, v in shares.items()},
        "share_sd": {k: float(np.std(v)) for k, v in shares.items()},
        "share_range": {k: (float(np.min(v)), float(np.max(v)))
                        for k, v in shares.items()},
        "pixels_ever_flipped": float((flipped > 0)[valid].mean()),
        "pixels_flipped_often": float((flipped > n * 0.5)[valid].mean()),
    }


def write_raster(path: Path, arr: np.ndarray, grid: Grid) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path, "w", driver="GTiff", height=grid.height, width=grid.width,
        count=1, dtype="float32", crs=grid.crs, transform=grid.transform,
        nodata=np.nan, compress="deflate",
    ) as dst:
        dst.write(arr.astype("float32"), 1)


# --- fuzzy membership ------------------------------------------------------
#
# Both published studies use crisp breaks: 1,600 m is class 2 and 1,601 m is
# class 1. Nothing in apple physiology changes across that metre, and the DEM
# itself has a vertical error of several metres, so the break is an artefact of
# reporting rather than a real boundary. Fuzzy membership replaces each step
# with a linear ramp of width `band`, which does not invent information -- it
# declines to assert a precision the source never had.

def _ramp(x: np.ndarray, lo: float, hi: float, band: float) -> np.ndarray:
    """Membership of the interval [lo, hi], ramping over `band` at each edge."""
    left = np.clip((x - (lo - band)) / band, 0, 1) if lo > -np.inf else 1.0
    right = np.clip(((hi + band) - x) / band, 0, 1) if hi < np.inf else 1.0
    return np.minimum(left, right)


def _fuzzy_score(x: np.ndarray, bands: list[tuple[float, float, float]],
                 width: float) -> np.ndarray:
    """bands = [(lo, hi, class_value), ...]. Returns the membership-weighted
    mean class, so a pixel sitting on a boundary scores between the two."""
    num = np.zeros_like(x, dtype="float64")
    den = np.zeros_like(x, dtype="float64")
    for lo, hi, cls in bands:
        mu = _ramp(x, lo, hi, width)
        num += mu * cls
        den += mu
    out = np.where(den > 0, num / np.where(den == 0, 1, den), np.nan)
    return np.where(np.isnan(x), np.nan, out)


def classify_fuzzy(stack: LayerStack) -> dict[str, np.ndarray]:
    """Same breaks as `_classify`, softened. Band widths are chosen as the
    measurement resolution of each layer, not tuned: 30 m for a 30 m DEM,
    0.5 C for the lapse rate over 100 m, 50 mm for precipitation, 5 degrees
    for slope, 10 degrees for aspect."""
    inf = np.inf
    f = {}
    f["elevation"] = _fuzzy_score(stack.elevation, [
        (1601, 1900, 1.0), (1400, 1601, 2.0), (1900, 2100, 2.0),
        (2100, 2700, 3.0), (-inf, 1400, 3.0), (2700, inf, 4.0)], 30.0)
    f["temperature"] = _fuzzy_score(stack.temperature, [
        (11.6, 15.0, 1.0), (9.6, 11.6, 2.0), (6.5, 9.6, 3.0),
        (-inf, 6.5, 4.0), (15.0, inf, 4.0)], 0.5)
    f["slope"] = _fuzzy_score(stack.slope, [
        (-inf, 10, 1.0), (10, 20, 2.0), (20, 30, 3.0), (30, inf, 4.0)], 5.0)
    f["rainfall"] = _fuzzy_score(stack.rainfall, [
        (900, 1150, 1.0), (1150, 1250, 2.0), (1250, 1350, 3.0),
        (-inf, 900, 4.0), (1350, inf, 4.0)], 50.0)
    f["aspect"] = _fuzzy_score(stack.aspect, [
        (67.5, 112.5, 1.0), (112.5, 157.5, 2.0), (157.5, 292.5, 3.0),
        (292.5, 360, 4.0), (0, 67.5, 4.0)], 10.0)
    crisp = _classify(stack)
    f["soil_texture"] = crisp["soil_texture"]   # categorical, no ramp possible
    return f


def boundary_fragility(stack: LayerStack, weights: dict[str, float]) -> dict:
    """How much of the map sits close enough to a class break that the crisp
    and fuzzy treatments disagree?"""
    crisp_ls = overlay(_classify(stack), weights)
    fuzzy_ls = overlay(classify_fuzzy(stack), weights)
    ca, cb = to_class(crisp_ls), to_class(fuzzy_ls)
    valid = ~np.isnan(ca) & ~np.isnan(cb)
    return {
        "mean_abs_ls_shift": float(np.nanmean(np.abs(crisp_ls - fuzzy_ls))),
        "class_changed": float((ca != cb)[valid].mean()),
        "crisp_shares": class_shares(ca),
        "fuzzy_shares": class_shares(cb),
    }


# --- masking to the Valley districts ---------------------------------------

#: The ten districts of the Kashmir Valley, as GADM 4.1 spells them. Note
#: Badgam (not Budgam), Bandipore (not Bandipora), Shupiyan (not Shopian) --
#: see data/boundaries/district_name_crosswalk.csv.
VALLEY_DISTRICTS = [
    "Anantnag", "Badgam", "Bandipore", "Baramulla", "Ganderbal",
    "Kulgam", "Kupwara", "Pulwama", "Shupiyan", "Srinagar",
]


def valley_mask(grid: Grid, districts: list[str] | None = None) -> np.ndarray:
    """Rasterise the Valley districts onto the grid.

    Without this, a rectangular bbox over Kashmir is 64% above 2,100 m --
    it is mostly Pir Panjal and Great Himalaya, not the apple valley. Class
    shares computed on the bbox are therefore not comparable with a published
    figure computed on the watershed, and comparing them anyway would look
    like a discrepancy that is really a difference of study area.
    """
    import geopandas as gpd
    from rasterio.features import rasterize

    gdf = gpd.read_file(DATA / "boundaries" / "jk_districts.geojson")
    sel = gdf[gdf["NAME_2"].isin(districts or VALLEY_DISTRICTS)]
    if sel.empty:
        raise ValueError("no districts matched -- check GADM spellings")
    return rasterize(
        [(geom, 1) for geom in sel.geometry],
        out_shape=grid.shape, transform=grid.transform,
        fill=0, dtype="uint8",
    ).astype(bool)

