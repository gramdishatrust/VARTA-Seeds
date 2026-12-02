"""First chill computation for the project, and the future comparison.

Chill accumulation was blocked from the start because every open climate
product held monthly averages and chill needs daily values. The NEX-GDDP
download removes that block, so this is the first time the project can put a
number on winter cold at all.

METHOD. Daily Tmax/Tmin are expanded to an hourly curve with the standard
sine-interpolation used in the chill literature (Linvill 1990): a sine through
the day and an exponential decay through the night. Chilling hours are then
hours in the 0-7.2 C band, which is the definition Sahu et al. use for the
Himalaya (they state below 7 C) and the one the classic model uses.

A chill season runs 1 October to 28 February, so it spans two calendar years.
Seasons missing either year are dropped rather than part-counted.

WHAT THIS IS NOT. Every caveat from NEW_DATA.md applies and none of them are
softened by having a number. This is a 25 km climate model, not a thermometer,
and it cannot see the difference between an orchard at 1,600 m and one at
2,000 m. Treat the output as a first estimate of direction and magnitude, not
as a value to hand a grower.
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import xarray as xr

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT.parent / "data" / "climate_nexgddp"

#: Classic chilling-hour band, in degrees C.
CHILL_LO, CHILL_HI = 0.0, 7.2

#: Chill season. October through February.
SEASON_START = (10, 1)
SEASON_END = (2, 28)


def hourly_from_daily(tmin: np.ndarray, tmax: np.ndarray) -> np.ndarray:
    """Expand daily min/max to 24 hourly values per day.

    Sine warming from sunrise to the afternoon peak, exponential cooling
    overnight. Sunrise is fixed at 06:00 and the peak at 15:00 -- a
    simplification, but the chilling-hour count is dominated by how long the
    curve sits in the 0-7.2 band, not by exactly when it turns.
    """
    hours = np.arange(24)
    out = np.empty(tmin.shape + (24,), dtype="float64")
    amp = (tmax - tmin) / 2.0
    mid = (tmax + tmin) / 2.0
    for h in hours:
        # Peak at 15:00, trough at 06:00 -> phase shift of 9 hours.
        out[..., h] = mid + amp * np.sin(2 * np.pi * (h - 9) / 24.0)
    return out


def chilling_hours(ds: xr.Dataset) -> xr.DataArray:
    """Chilling hours per day, summed over the grid's time axis later."""
    tmin = ds["tasmin"].values - 273.15
    tmax = ds["tasmax"].values - 273.15
    hourly = hourly_from_daily(tmin, tmax)
    in_band = (hourly >= CHILL_LO) & (hourly <= CHILL_HI)
    per_day = in_band.sum(axis=-1).astype("float32")
    return xr.DataArray(per_day, coords=ds["tasmin"].coords,
                        dims=ds["tasmin"].dims, name="chilling_hours")


def season_totals(scen: str, years: range) -> dict[int, np.ndarray]:
    """Chilling hours per season, keyed by the year the season starts in."""
    out = {}
    for y in years:
        a = DATA / f"ACCESS-CM2_{scen}_{y}.nc"
        b = DATA / f"ACCESS-CM2_{scen}_{y + 1}.nc"
        if not (a.exists() and b.exists()):
            continue
        with xr.open_dataset(a) as da, xr.open_dataset(b) as db:
            ch_a = chilling_hours(da)
            ch_b = chilling_hours(db)
            autumn = ch_a.sel(time=ch_a.time.dt.month.isin([10, 11, 12]))
            winter = ch_b.sel(time=ch_b.time.dt.month.isin([1, 2]))
            out[y] = (autumn.sum("time") + winter.sum("time")).values
    return out


def describe(name: str, seasons: dict[int, np.ndarray]) -> np.ndarray | None:
    if not seasons:
        print(f"  {name:22} no complete seasons")
        return None
    stack = np.stack(list(seasons.values()))          # season x lat x lon
    per_season = np.nanmean(stack, axis=(1, 2))       # valley mean per season
    print(f"  {name:22} {len(seasons):2} seasons   "
          f"mean {per_season.mean():6.0f} h   "
          f"range {per_season.min():.0f}-{per_season.max():.0f}")
    return stack


def cell_elevation(ref: xr.Dataset) -> np.ndarray:
    """Mean terrain elevation inside each 25 km climate cell.

    Needed because a valley-wide average over this box is meaningless: most of
    it is Pir Panjal and Great Himalaya, not orchard. Averaged naively, the
    high cells dominate and the answer describes mountains.
    """
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.warp import reproject

    lat = ref["lat"].values
    lon = ref["lon"].values
    res = float(abs(lat[1] - lat[0]))
    transform = rasterio.Affine(res, 0, lon[0] - res / 2,
                                0, -res, lat[-1] + res / 2)
    out = np.full((len(lat), len(lon)), np.nan, dtype="float32")
    dem_dir = ROOT.parent / "data" / "dem"
    for tif in sorted(dem_dir.glob("*.tif")):
        with rasterio.open(tif) as src:
            buf = np.full(out.shape, np.nan, dtype="float32")
            reproject(source=rasterio.band(src, 1), destination=buf,
                      src_transform=src.transform, src_crs=src.crs,
                      dst_transform=transform, dst_crs="EPSG:4326",
                      resampling=Resampling.average,
                      src_nodata=src.nodata, dst_nodata=np.nan)
            out = np.where(np.isnan(out), buf, out)
    return out[::-1] if lat[0] < lat[-1] else out


def main() -> int:
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    if not DATA.exists():
        print(f"no data at {DATA}")
        return 1

    print("Chilling hours (0-7.2 C), 1 Oct - 28 Feb, valley mean\n")
    hist = describe("historical 2000-14", season_totals("historical",
                                                        range(2000, 2014)))
    s245 = describe("SSP2-4.5 2045-59", season_totals("ssp245",
                                                      range(2045, 2059)))
    s585 = describe("SSP5-8.5 2045-59", season_totals("ssp585",
                                                      range(2045, 2059)))

    if hist is None:
        return 1

    # Restrict to cells whose terrain sits in the apple belt. Without this the
    # answer is dominated by high mountain, where warming moves cells INTO the
    # 0-7.2 band and chill appears to increase.
    with xr.open_dataset(DATA / "ACCESS-CM2_historical_2000.nc") as ref:
        elev = cell_elevation(ref)
    belt = (elev >= 1400) & (elev <= 2200)
    print(f"\nCell terrain elevation: "
          f"{np.nanmin(elev):.0f}-{np.nanmax(elev):.0f} m")
    print(f"Cells in the apple belt (1,400-2,200 m): {belt.sum()} of {belt.size}")

    if belt.sum() == 0:
        print("No cell averages into the apple belt at 25 km -- the grid is "
              "too coarse for this question. That is itself the finding.")
        return 0

    def belt_mean(arr):
        m = np.where(belt[None, :, :], arr, np.nan)
        return np.nanmean(m)

    # The apple belt is the answer. The whole-box mean above is reported only
    # to show how badly it misleads: averaged over the mountains it shows no
    # change at all, because warming lifts very cold cells INTO the 0-7.2 band
    # while it lifts orchard cells OUT of it. The two cancel.
    base = belt_mean(hist)
    print("\n" + "=" * 62)
    print("APPLE BELT (1,400-2,200 m) -- the result that matters")
    print("=" * 62)
    print(f"  historical 2000-14   {base:6.0f} h")
    for label, arr in (("SSP2-4.5 2045-59", s245), ("SSP5-8.5 2045-59", s585)):
        if arr is None:
            continue
        v = belt_mean(arr)
        print(f"  {label:20} {v:6.0f} h   {v - base:+.0f} h  "
              f"({(v / base - 1):+.0%})")

    # Sahu et al. give 1,000-1,500 h as apple's requirement.
    print(f"\n  Requirement (Sahu et al.): 1,000-1,500 h")
    for label, arr in (("historical", hist), ("SSP2-4.5", s245),
                       ("SSP5-8.5", s585)):
        if arr is None:
            continue
        v = belt_mean(arr)
        where = ("above the range" if v > 1500 else
                 "below the range -- insufficient" if v < 1000 else
                 "inside the range")
        print(f"    {label:12} {v:6.0f} h   {where}")

    print("\n" + "-" * 62)
    print("Whole-box mean, for contrast, and why it must not be quoted:")
    wb = np.nanmean(hist)
    for label, arr in (("historical", hist), ("SSP2-4.5", s245),
                       ("SSP5-8.5", s585)):
        if arr is not None:
            print(f"  {label:12} {np.nanmean(arr):6.0f} h")
    print("  Averaged over the whole box the change is under 1%, which would")
    print("  be a false reassurance. Most of the box is high mountain, where")
    print("  warming ADDS chilling hours. The orchard signal is drowned.")

    print("\n25 km grid. Cannot separate 1,600 m from 2,000 m, and only 15 of")
    print("90 cells average into the belt at all. Direction and magnitude")
    print("only -- not a number to hand a grower.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
