"""Download daily Tmax/Tmin for the Kashmir Valley from NASA NEX-GDDP-CMIP6.

Why this matters: chill accumulation needs DAILY temperature, and every open
product we had held monthly averages only. That is why the chill layer has
been blocked on a data request since the start.

NEX-GDDP-CMIP6 is bias-corrected, statistically downscaled CMIP6 output at
0.25 degrees (~25 km), daily, covering 1950-2014 historical and 2015-2100 under
SSP scenarios. NASA serves it over OPeNDAP, so we pull only the Valley box --
about 90 cells -- instead of the 233 MB global file per year.

WHAT THIS IS NOT. It is a model reanalysis, not a weather station. At ~25 km a
single cell spans most of the Valley floor, so it CANNOT resolve how chill
varies with elevation, which is the question a site-specific recommendation
actually asks. The SKUAST-K station request is still needed, both for
elevation detail and to check these values against a real thermometer.

What it DOES give us, today, without waiting:
  * a daily series long enough to compute chill at all
  * the same series under future scenarios, so the climate-shift question the
    whole proposal rests on becomes answerable
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import xarray as xr

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / "data" / "climate_nexgddp"

BASE = ("https://ds.nccs.nasa.gov/thredds/dodsC/AMES/NEX/GDDP-CMIP6/"
        "{model}/{scen}/{run}/{var}/"
        "{var}_day_{model}_{scen}_{run}_gn_{year}_v2.0.nc")

#: One model to start with. ACCESS-CM2 is widely used and complete for the
#: variables we need. A multi-model ensemble is the right thing eventually --
#: a single model is one opinion about the future, not a forecast.
MODEL, RUN = "ACCESS-CM2", "r1i1p1f1"

#: Valley box with a margin, from the published lat/lon arrays.
LAT = slice(32.8, 35.2)
LON = slice(73.8, 76.0)

#: Chill accumulates over a winter that spans two calendar years, so a run of
#: consecutive years is required -- single years cannot be used.
PERIODS = [
    ("historical", range(2000, 2015)),     # 15 winters, the baseline
    ("ssp245", range(2045, 2060)),         # middle-of-the-road future
    ("ssp585", range(2045, 2060)),         # high-emissions future
]
VARS = ("tasmax", "tasmin")


def fetch(var: str, scen: str, year: int) -> xr.Dataset | None:
    url = BASE.format(model=MODEL, scen=scen, run=RUN, var=var, year=year)
    try:
        ds = xr.open_dataset(url, decode_times=True)
    except Exception as exc:
        print(f"    ! {scen} {var} {year}: {type(exc).__name__}")
        return None
    try:
        sub = ds.sel(lat=LAT, lon=LON).load()
    finally:
        ds.close()
    return sub


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    t0, made, skipped, failed = time.time(), 0, 0, 0

    for scen, years in PERIODS:
        for year in years:
            dest = OUT / f"{MODEL}_{scen}_{year}.nc"
            if dest.exists():
                skipped += 1
                continue
            parts = {}
            for var in VARS:
                sub = fetch(var, scen, year)
                if sub is None:
                    failed += 1
                    break
                parts[var] = sub[var]
            if len(parts) != len(VARS):
                continue
            # Kelvin in, Kelvin out -- conversion happens once, in the chill
            # code, so the raw download stays faithful to the source.
            xr.Dataset(parts).to_netcdf(dest)
            made += 1
            print(f"  {dest.name}  {dest.stat().st_size/1024:.0f} KB")

    total = sum(f.stat().st_size for f in OUT.glob("*.nc"))
    print(f"\n{made} written, {skipped} already present, {failed} failed")
    print(f"{len(list(OUT.glob('*.nc')))} files, {total/1048576:.1f} MB total, "
          f"{time.time()-t0:.0f}s")
    print(f"-> {OUT}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
