"""Spring frost risk after budbreak — mapped for Kashmir for the first time.

The idea. A frost in January is harmless; the tree is dormant. The same frost
in April, after the buds have opened, destroys the crop. So frost risk is not a
property of the weather alone — it depends on how far the tree has developed,
and that depends on how warm the spring has been.

This matters *because* of the chill result. Warming does two things at once: it
cuts winter chill, and it brings budbreak forward into the part of spring when
frosts still happen. They are the same story from opposite ends, and no
published Kashmir study maps either.

METHOD
  1. Accumulate growing degree days from 1 January, base 4 C, which is the
     protocol Sidiqui et al. use for Kashmir apple.
  2. Find the date each phenological stage is reached, using GDD thresholds
     MEASURED IN KASHMIR for Gala Redlum (Sidiqui et al., 2023-25 means).
  3. From each stage until the next, compare daily minimum temperature against
     that stage's critical damage temperature.
  4. A season is damaged if any such event occurs. Risk is the share of
     seasons damaged.
  5. Done per 25 km cell across a range of elevation offsets, then applied to
     the 30 m terrain, exactly as the chill surface is.

TWO SOURCES, TWO CONFIDENCE LEVELS — stated because they differ
  * The GDD thresholds are Kashmir-measured, on the cultivar most widely
    planted in new orchards. Strong.
  * The critical damage temperatures are the standard tree-fruit values from
    North American extension services. They are not Kashmir-measured, and no
    Kashmir source we hold publishes any. The shape of the result does not
    depend on them (a colder or warmer set shifts risk up or down uniformly),
    but the absolute percentages do.

WHAT THIS IS NOT. One cultivar. Daily minima from a 25 km model, downscaled by
lapse rate, so cold-air pooling in valley bottoms — the classic frost
mechanism — is invisible to it. Frost risk is probably UNDERSTATED in exactly
the places that flood with cold air on still nights.
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import rasterio
import xarray as xr
from rasterio.enums import Resampling
from rasterio.warp import reproject

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from varta import surface as S  # noqa: E402

NEX = ROOT.parent / "data" / "climate_nexgddp"
OUT = ROOT / "outputs"

GDD_BASE = 4.0
LAPSE = 0.50                       # C per 100 m, Fayaz et al.
OFFSETS = np.arange(-2500, 2001, 100, dtype="float64")

#: Accumulated GDD at each stage, Gala Redlum at SKUAST-K Shalimar.
#: Mean of the three published seasons (Sidiqui et al., 2026).
#: Critical temperature is the standard 10%-kill value from North American
#: extension tables -- NOT Kashmir-measured. See module docstring.
STAGES = [
    ("silver tip",       80.6,  -9.4),
    ("green tip",       103.7,  -7.8),
    ("half inch green", 131.9,  -5.6),
    ("tight cluster",   177.6,  -3.9),
    ("first pink",      217.7,  -2.8),
    ("full pink",       259.3,  -2.8),
    ("king bloom",      306.9,  -2.2),
    ("full bloom",      345.9,  -2.2),
    ("petal fall",      403.9,  -2.2),
]

PERIODS = {"historical": range(2000, 2015),
           "ssp245": range(2045, 2060),
           "ssp585": range(2045, 2060)}


def damaged_fraction(tmin, tmax, shift):
    """Share of seasons with at least one damaging frost, per grid cell.

    tmin/tmax: (season, day, lat, lon) for 1 Jan - 30 Jun.
    """
    tn = tmin + shift
    tx = tmax + shift
    gdd = np.maximum(((tn + tx) / 2.0) - GDD_BASE, 0.0).cumsum(axis=1)

    damaged = np.zeros(tn.shape[0:1] + tn.shape[2:], dtype=bool)
    for i, (_, thresh, crit) in enumerate(STAGES):
        reached = gdd >= thresh
        if i + 1 < len(STAGES):
            # Window is this stage until the next one begins.
            window = reached & ~(gdd >= STAGES[i + 1][1])
        else:
            window = reached
        damaged |= (window & (tn <= crit)).any(axis=1)
    return damaged.mean(axis=0)


def spring_series(scen: str, years: range):
    tmins, tmaxs = [], []
    for y in years:
        f = NEX / f"ACCESS-CM2_{scen}_{y}.nc"
        if not f.exists():
            continue
        with xr.open_dataset(f) as ds:
            sel = ds.sel(time=ds.time.dt.month <= 6)
            tmins.append(sel["tasmin"].values[:181] - 273.15)
            tmaxs.append(sel["tasmax"].values[:181] - 273.15)
    if not tmins:
        return None, None
    n = min(a.shape[0] for a in tmins)
    return (np.stack([a[:n] for a in tmins]),
            np.stack([a[:n] for a in tmaxs]))


def cell_elevation(lat, lon, res):
    transform = rasterio.Affine(res, 0, lon[0] - res / 2,
                                0, -res, lat[-1] + res / 2)
    out = np.full((len(lat), len(lon)), np.nan, dtype="float32")
    for tif in sorted((ROOT.parent / "data" / "dem").glob("*.tif")):
        with rasterio.open(tif) as src:
            buf = np.full(out.shape, np.nan, dtype="float32")
            reproject(source=rasterio.band(src, 1), destination=buf,
                      src_transform=src.transform, src_crs=src.crs,
                      dst_transform=transform, dst_crs="EPSG:4326",
                      resampling=Resampling.average,
                      src_nodata=src.nodata, dst_nodata=np.nan)
            out = np.where(np.isnan(out), buf, out)
    return out[::-1] if lat[0] < lat[-1] else out


def to_terrain(table, cell_elev, lat, lon, grid, fine_elev):
    flon, flat = grid.lonlat()
    res = float(abs(lat[1] - lat[0]))
    ci = np.clip(((lat[0] - flat) / res).round().astype(int) if lat[0] > lat[-1]
                 else ((flat - lat[0]) / res).round().astype(int),
                 0, len(lat) - 1)
    cj = np.clip(((flon - lon[0]) / res).round().astype(int), 0, len(lon) - 1)
    out = np.full(grid.shape, np.nan, dtype="float32")
    for r in range(grid.height):
        base = cell_elev[ci[r], cj]
        offs = fine_elev[r] - base
        idx = np.clip(np.searchsorted(OFFSETS, offs), 1, len(OFFSETS) - 1)
        lo, hi = OFFSETS[idx - 1], OFFSETS[idx]
        w = np.where(hi > lo, (offs - lo) / (hi - lo), 0.0)
        out[r] = (table[idx - 1, ci[r], cj] * (1 - w)
                  + table[idx, ci[r], cj] * w)
    out[np.isnan(fine_elev)] = np.nan
    return out


def main() -> int:
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    OUT.mkdir(exist_ok=True)
    grid = S.make_grid(0.0025)
    mask = S.valley_mask(grid)
    fine_elev = S._read_onto(sorted((ROOT.parent / "data" / "dem").glob("*.tif")),
                             grid)
    belt = mask & (fine_elev >= 1400) & (fine_elev <= 2200)

    with xr.open_dataset(NEX / "ACCESS-CM2_historical_2000.nc") as ref:
        lat, lon = ref["lat"].values, ref["lon"].values
    res = float(abs(lat[1] - lat[0]))
    cell_elev = cell_elevation(lat, lon, res)

    print("Spring frost after budbreak -- share of seasons with damage")
    print(f"GDD base {GDD_BASE} C from 1 Jan; stage thresholds Kashmir-measured "
          f"(Gala Redlum)\nCritical temperatures from extension tables, NOT "
          f"Kashmir-measured\n")

    results = {}
    for scen, years in PERIODS.items():
        tmin, tmax = spring_series(scen, years)
        if tmin is None:
            continue
        table = np.empty((len(OFFSETS),) + tmin.shape[2:], dtype="float32")
        for i, off in enumerate(OFFSETS):
            table[i] = damaged_fraction(tmin, tmax, -off * LAPSE / 100.0)
        surf = to_terrain(table, cell_elev, lat, lon, grid, fine_elev)
        results[scen] = surf
        S.write_raster(OUT / f"frost_risk_{scen}.tif", surf, grid)
        b = belt & ~np.isnan(surf)
        print(f"  {scen:11} belt mean {np.nanmean(surf[b]):5.0%}   "
              f"area above 1-in-3 risk: {np.nanmean(surf[b] > 0.33):4.0%}")

    if "historical" in results and len(results) > 1:
        h = results["historical"]
        b = belt & ~np.isnan(h)
        base = np.nanmean(h[b])
        print("\n" + "=" * 60)
        print("CHANGE BY 2045-59, apple belt")
        print("=" * 60)
        for scen in ("ssp245", "ssp585"):
            if scen not in results:
                continue
            v = np.nanmean(results[scen][b])
            print(f"  {scen:9} {v:5.0%}   {(v - base) * 100:+.0f} pp"
                  f"   ({(v / base - 1) if base else 0:+.0%} relative)")

        print("\n  Belt area where more than one season in three is damaged:")
        for scen in ("historical", "ssp245", "ssp585"):
            if scen in results:
                bb = belt & ~np.isnan(results[scen])
                print(f"    {scen:11} {np.nanmean(results[scen][bb] > 0.33):5.0%}")

    # --- the diagnostic that explains the zeros -------------------------
    tmin, tmax = spring_series("historical", PERIODS["historical"])
    print("\n" + "=" * 60)
    print("WHY THE BELT SHOWS NO RISK")
    print("=" * 60)
    print("  Damage fraction by elevation offset from each cell's mean:")
    for off in (-1000, -500, 0, 500, 1000, 2000):
        d = damaged_fraction(tmin, tmax, -off * LAPSE / 100.0)
        print(f"    {off:+6d} m   max {d.max():4.0%}   mean {d.mean():4.0%}")

    sh = -2000 * LAPSE / 100.0
    tn, tx = tmin + sh, tmax + sh
    gdd = np.maximum(((tn + tx) / 2.0) - GDD_BASE, 0.0).cumsum(axis=1)
    after = gdd >= STAGES[0][1]
    post = np.where(after, tn, np.nan)
    cold = int(np.nansum(post <= -2.2))
    print(f"\n  Post-budbreak days below -2.2 C, at +2000 m: "
          f"{cold:,} of {int(after.sum()):,}  ({cold / after.sum():.2%})")
    print(f"  Coldest post-budbreak minimum at +2000 m: {np.nanmin(post):.1f} C,"
          f" against a silver-tip critical of {STAGES[0][2]} C")

    print("""
  Two readings, and the first is the likelier:

  1. THE DATA CANNOT SEE FROST. A 25 km cell reports a spatial mean minimum.
     Radiative frost is a still-night, sub-kilometre event: cold air drains
     downhill and pools in valley bottoms, and the coldest point in a cell can
     sit several degrees below the cell's average. Lapse-rate downscaling
     shifts the whole field up and down; it cannot create local minima the
     source never contained.

  2. ALTITUDE PROTECTS BY DELAY. Higher ground reaches budbreak later, so the
     tree is still cold-hardy when the frosts occur. That is why risk in this
     model appears only 500-1000 m BELOW the belt, where budbreak is pulled
     forward into the frost window. The mechanism is real -- the model simply
     shows it in the wrong place, because it cannot resolve the cold.

  CONCLUSION: spring frost cannot be answered with this data, and we can now
  say exactly why, and exactly what would fix it -- station minima, or an
  hourly reanalysis fine enough to carry cold-air drainage. That is a specific
  and defensible ask, which is a better argument for the SKUAST-K request than
  restating that we would like the data.""")

    print(f"\nwrote {len(results)} rasters -> outputs/frost_risk_*.tif")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
