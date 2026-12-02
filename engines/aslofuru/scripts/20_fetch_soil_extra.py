"""Extend the soil layer with three SoilGrids properties we did not fetch.

We hold pH, clay, sand, silt, organic carbon and CEC. Three more are directly
relevant to whether an orchard will do well, and each maps onto something the
published suitability models either use or should:

  nitrogen  total soil nitrogen -- fertility
  bdod      bulk density -- compaction, and a proxy for rooting resistance
  cfvo      coarse fragments (stones) by volume -- Dhami et al. (2012) rate the
            upper hills unsuitable partly because of "skeletal soils", and this
            is the layer that measures exactly that

Same WCS pattern and bounding box as the original soil fetch, so the new
rasters line up with the old ones without resampling.

NOTE the units. SoilGrids ships scaled integers: nitrogen cg/kg, bulk density
cg/cm3, coarse fragments per mille. Divide before use -- site.py already does
this for the properties it reads.
"""
from __future__ import annotations

import time
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "data" / "soil"

#: Same box as data/soil: 73.5-76.5 E, 32.0-35.5 N, EPSG:4326.
BBOX = "73.5,32.0,76.5,35.5"
WIDTH, HEIGHT = 1200, 1400

URL = ("https://maps.isric.org/mapserv?map=/map/{prop}.map"
       "&SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCoverage"
       "&COVERAGEID={prop}_{depth}_mean&FORMAT=GEOTIFF_INT16"
       "&SUBSET=long({w},{e})&SUBSET=lat({s},{n})"
       "&SUBSETTINGCRS=http://www.opengis.net/def/crs/EPSG/0/4326"
       "&OUTPUTCRS=http://www.opengis.net/def/crs/EPSG/0/4326")

PROPS = ["nitrogen", "bdod", "cfvo"]
DEPTHS = ["0-5cm", "5-15cm", "15-30cm"]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    w, s, e, n = BBOX.split(",")
    made = skipped = failed = 0
    t0 = time.time()

    for prop in PROPS:
        for depth in DEPTHS:
            dest = OUT / f"{prop}_{depth}_mean.tif"
            if dest.exists() and dest.stat().st_size > 1024:
                skipped += 1
                continue
            url = URL.format(prop=prop, depth=depth, w=w, e=e, s=s, n=n)
            try:
                with urllib.request.urlopen(url, timeout=300) as r:
                    data = r.read()
                if len(data) < 1024 or data[:2] not in (b"II", b"MM"):
                    raise ValueError(f"not a GeoTIFF ({len(data)} bytes)")
                dest.write_bytes(data)
                made += 1
                print(f"  {dest.name:28} {len(data)/1024:6.0f} KB")
            except Exception as exc:
                failed += 1
                print(f"  ! {dest.name:28} {type(exc).__name__}: {exc}")

    total = sum(f.stat().st_size for f in OUT.glob("*.tif"))
    print(f"\n{made} fetched, {skipped} already present, {failed} failed")
    print(f"soil/ now holds {len(list(OUT.glob('*.tif')))} rasters, "
          f"{total/1048576:.0f} MB  ({time.time()-t0:.0f}s)")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
