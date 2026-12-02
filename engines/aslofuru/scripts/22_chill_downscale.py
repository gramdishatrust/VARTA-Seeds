"""Build a chill surface at terrain resolution — a dataset that does not exist.

The gap this fills. NEX-GDDP gives daily temperature at 25 km. A Kashmir
orchard's chill is decided by its elevation, and a 25 km cell spans 1,500 m of
relief. So the raw product cannot answer the question a grower asks, and no
published Kashmir study maps chill at all -- both AHP models omit it entirely,
and Sahu et al. stop at district level in Himachal.

What this does. For each 25 km cell we compute chilling hours as a *function of
elevation offset*, by shifting the daily temperature series up and down a
lapse rate and recomputing. That gives a small lookup table per cell. The
lookup is then applied to the 30 m DEM, resampled to ~230 m, so every pixel
gets the chill implied by its own height rather than its cell's average height.

Why a lookup and not a per-pixel run: 486,000 pixels x 151 days x 24 hours is
needless. Chill depends on the pixel only through its elevation, so a curve
per cell is exact for this method and thousands of times cheaper.

LAPSE RATE. Fayaz et al. report 0.5 C/100 m for this valley. Our own CHELSA
check gave 0.42 C/100 m between Shalimar and Pahnoo. Both are run and both are
reported, because the difference is not negligible and picking one silently
would hide a real uncertainty.

WHAT THIS IS NOT. Lapse-rate downscaling assumes temperature falls linearly
with height and that the cell's daily pattern holds everywhere inside it. Real
mountain valleys have inversions, cold-air pooling and aspect effects that
break both assumptions, and winter is when inversions are strongest -- exactly
the season this measures. It is a physically-motivated interpolation, not an
observation, and the station series is what would test it.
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

CHILL_LO, CHILL_HI = 0.0, 7.2
LAPSE_RATES = {"fayaz_0.50": 0.50, "chelsa_0.42": 0.42}   # C per 100 m

#: Elevation offsets to tabulate, relative to each cell's mean terrain height.
OFFSETS = np.arange(-2500, 2001, 100, dtype="float64")

PERIODS = {
    "historical": range(2000, 2014),
    "ssp245": range(2045, 2059),
    "ssp585": range(2045, 2059),
}


def hourly(tmin, tmax):
    h = np.arange(24)
    amp = (tmax - tmin) / 2.0
    mid = (tmax + tmin) / 2.0
    return mid[..., None] + amp[..., None] * np.sin(2 * np.pi * (h - 9) / 24.0)


def season_series(scen: str, years: range):
    """Concatenated Oct-Feb daily tmin/tmax for every complete season."""
    tmins, tmaxs = [], []
    for y in years:
        a, b = NEX / f"ACCESS-CM2_{scen}_{y}.nc", NEX / f"ACCESS-CM2_{scen}_{y+1}.nc"
        if not (a.exists() and b.exists()):
            continue
        with xr.open_dataset(a) as da, xr.open_dataset(b) as db:
            for ds, months in ((da, [10, 11, 12]), (db, [1, 2])):
                sel = ds.sel(time=ds.time.dt.month.isin(months))
                tmins.append(sel["tasmin"].values - 273.15)
                tmaxs.append(sel["tasmax"].values - 273.15)
    if not tmins:
        return None, None, 0
    n_seasons = len([y for y in years
                     if (NEX / f"ACCESS-CM2_{scen}_{y}.nc").exists()
                     and (NEX / f"ACCESS-CM2_{scen}_{y+1}.nc").exists()])
    return np.concatenate(tmins), np.concatenate(tmaxs), n_seasons


def chill_lookup(tmin, tmax, n_seasons, lapse):
    """Chilling hours per season for each (offset, lat, lon)."""
    table = np.empty((len(OFFSETS),) + tmin.shape[1:], dtype="float32")
    for i, off in enumerate(OFFSETS):
        shift = -off * lapse / 100.0           # higher ground is colder
        hrs = hourly(tmin + shift, tmax + shift)
        table[i] = ((hrs >= CHILL_LO) & (hrs <= CHILL_HI)).sum(axis=(0, -1))
    return table / max(n_seasons, 1)


def cell_elevation(lat, lon, grid_res):
    transform = rasterio.Affine(grid_res, 0, lon[0] - grid_res / 2,
                                0, -grid_res, lat[-1] + grid_res / 2)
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


def apply_to_terrain(table, cell_elev, lat, lon, grid):
    """Map the per-cell lookup onto the fine terrain grid."""
    fine_elev = S._read_onto(sorted((ROOT.parent / "data" / "dem").glob("*.tif")),
                             grid)
    # Which coarse cell each fine pixel falls in.
    flon, flat = grid.lonlat()
    res = float(abs(lat[1] - lat[0]))
    ci = np.clip(((lat[0] - flat) / res).round().astype(int)
                 if lat[0] > lat[-1] else
                 ((flat - lat[0]) / res).round().astype(int),
                 0, len(lat) - 1)
    cj = np.clip(((flon - lon[0]) / res).round().astype(int), 0, len(lon) - 1)

    out = np.full(grid.shape, np.nan, dtype="float32")
    for r in range(grid.height):
        row_i = ci[r]
        col_cells = cj
        base = cell_elev[row_i, col_cells]
        offs = fine_elev[r] - base
        idx = np.clip(np.searchsorted(OFFSETS, offs), 1, len(OFFSETS) - 1)
        lo, hi = OFFSETS[idx - 1], OFFSETS[idx]
        w = np.where(hi > lo, (offs - lo) / (hi - lo), 0.0)
        v0 = table[idx - 1, row_i, col_cells]
        v1 = table[idx, row_i, col_cells]
        out[r] = v0 * (1 - w) + v1 * w
    out[np.isnan(fine_elev)] = np.nan
    return out, fine_elev


def main() -> int:
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    OUT.mkdir(exist_ok=True)
    grid = S.make_grid(0.0025)
    mask = S.valley_mask(grid)

    with xr.open_dataset(NEX / "ACCESS-CM2_historical_2000.nc") as ref:
        lat, lon = ref["lat"].values, ref["lon"].values
    res = float(abs(lat[1] - lat[0]))
    cell_elev = cell_elevation(lat, lon, res)

    print(f"grid {grid.width}x{grid.height} @ ~230 m; "
          f"coarse cells {len(lat)}x{len(lon)} @ 25 km\n")

    results = {}
    for name, lapse in LAPSE_RATES.items():
        print(f"lapse {lapse} C/100 m")
        for scen, years in PERIODS.items():
            tmin, tmax, n = season_series(scen, years)
            if tmin is None:
                continue
            table = chill_lookup(tmin, tmax, n, lapse)
            surf, fine_elev = apply_to_terrain(table, cell_elev, lat, lon, grid)
            results[(name, scen)] = surf
            belt = mask & (fine_elev >= 1400) & (fine_elev <= 2200) & ~np.isnan(surf)
            S.write_raster(OUT / f"chill_{scen}_{name}.tif", surf, grid)
            print(f"  {scen:11} belt mean {np.nanmean(surf[belt]):6.0f} h   "
                  f"({int(belt.sum()):,} px)")
        print()

    print("=" * 64)
    print("CHANGE BY 2045-59, apple belt, at terrain resolution")
    print("=" * 64)
    fine_elev = S._read_onto(sorted((ROOT.parent / "data" / "dem").glob("*.tif")),
                             grid)
    belt = mask & (fine_elev >= 1400) & (fine_elev <= 2200)
    for name in LAPSE_RATES:
        h = results.get((name, "historical"))
        if h is None:
            continue
        b = belt & ~np.isnan(h)
        base = np.nanmean(h[b])
        print(f"\n  lapse {name}   baseline {base:.0f} h")
        for scen in ("ssp245", "ssp585"):
            f = results.get((name, scen))
            if f is None:
                continue
            v = np.nanmean(f[b])
            print(f"    {scen:8} {v:6.0f} h   {v - base:+.0f} h  "
                  f"({(v/base - 1):+.0%})")

    # How much of the belt drops below the stated requirement?
    print(f"\n  Belt area below 1,000 h (Sahu et al. lower bound):")
    for name in LAPSE_RATES:
        row = []
        for scen in ("historical", "ssp245", "ssp585"):
            f = results.get((name, scen))
            if f is None:
                continue
            b = belt & ~np.isnan(f)
            row.append(f"{scen} {np.nanmean(f[b] < 1000):.0%}")
        print(f"    {name:14} " + "   ".join(row))

    print(f"\nwrote {len(results)} rasters -> outputs/chill_*.tif")
    print("Lapse-rate downscaling, not observation. Winter inversions and "
          "cold-air pooling\nbreak the linear assumption exactly when it "
          "matters most. Station data would test it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
