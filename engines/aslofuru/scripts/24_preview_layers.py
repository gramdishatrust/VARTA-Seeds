"""Render each downloaded raster to a PNG you can actually look at.

A GeoTIFF is not a picture -- it stores one number per pixel (metres, degrees,
a land-cover code), often 16-bit, often single-band. Windows Photos usually
shows them black. This writes a readable preview of each layer over the
Kashmir bounding box, with a colour scale and the real value range printed.

Previews are for looking, not for analysis. Nothing here feeds a result.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt          # noqa: E402
import numpy as np                       # noqa: E402
import rasterio                          # noqa: E402
from rasterio.windows import from_bounds  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
OUT = ROOT / "paper" / "figures" / "layer_previews"

#: Kashmir bounding box used throughout the project.
BBOX = (73.5, 32.0, 76.5, 35.5)

#: file, title, colormap, and whether 0 should be treated as no-data.
LAYERS = [
    ("dem/Copernicus_DSM_COG_10_N33_00_E074_00_DEM.tif",
     "Elevation, Copernicus DEM (m)", "terrain", False),
    ("climate_chelsa/CHELSA_bio1_1981-2010_V.2.1.tif",
     "Mean annual temperature (raw, x0.1 K)", "RdYlBu_r", False),
    ("climate_chelsa/CHELSA_bio12_1981-2010_V.2.1.tif",
     "Annual rainfall (raw, x0.1 mm)", "YlGnBu", False),
    ("lulc/ESA_WorldCover_10m_2021_v200_N33E075_Map.tif",
     "Land cover class code, ESA WorldCover", "tab20", False),
    ("soil/clay_0-5cm_mean.tif",
     "Clay 0-5 cm (raw, x10 %)", "YlOrBr", True),
    ("soil/phh2o_0-5cm_mean.tif",
     "Soil pH 0-5 cm (raw, x10)", "PiYG", True),
]

#: Outputs the project produced itself, if they have been generated.
OUTPUTS = [
    ("chill_historical_fayaz_0.50.tif", "Chilling hours, 2000-2014", "Blues"),
    ("chill_ssp245_fayaz_0.50.tif", "Chilling hours, 2045-59 SSP2-4.5",
     "Blues"),
    ("frost_risk_historical.tif", "Spring frost risk, historical", "Reds"),
]


def read_box(path: Path, max_px: int = 1200):
    """Read the bbox, downsampled so the preview stays small."""
    with rasterio.open(path) as src:
        b = src.bounds
        w, s, e, n = BBOX
        # Clip the request to what the file actually covers.
        w, s = max(w, b.left), max(s, b.bottom)
        e, n = min(e, b.right), min(n, b.top)
        if not (w < e and s < n):
            return None, None, None
        win = from_bounds(w, s, e, n, src.transform)
        h = int(win.height)
        wd = int(win.width)
        step = max(1, int(max(h, wd) / max_px))
        arr = src.read(1, window=win,
                       out_shape=(max(1, h // step), max(1, wd // step)))
        return arr.astype("float64"), (w, e, s, n), src.nodata


def preview(path: Path, title: str, cmap: str, zero_nodata: bool):
    arr, extent, nodata = read_box(path)
    if arr is None:
        print(f"  ! {path.name}: does not cover the Kashmir box")
        return
    if nodata is not None:
        arr[arr == nodata] = np.nan
    if zero_nodata:
        arr[arr == 0] = np.nan
    arr[arr < -1e30] = np.nan

    fig, ax = plt.subplots(figsize=(7.2, 6.4), dpi=140)
    im = ax.imshow(arr, extent=extent, cmap=cmap, origin="upper")
    ax.set_title(title, fontsize=11)
    ax.set_xlabel("longitude")
    ax.set_ylabel("latitude")
    fig.colorbar(im, ax=ax, shrink=0.8)
    lo, hi = np.nanmin(arr), np.nanmax(arr)
    ax.text(0.01, -0.13, f"{path.name}\nvalues {lo:.1f} to {hi:.1f}  "
            f"·  {arr.shape[1]}x{arr.shape[0]} px shown",
            transform=ax.transAxes, fontsize=8, color="#6E7478", va="top")
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"{path.stem}.png"
    fig.savefig(dest, bbox_inches="tight")
    plt.close(fig)
    print(f"  {dest.name}   ({lo:.1f} to {hi:.1f})")


def main() -> int:
    print(f"writing to {OUT}\n")
    print("downloaded layers:")
    for rel, title, cmap, zn in LAYERS:
        p = DATA / rel
        if p.exists():
            preview(p, title, cmap, zn)
        else:
            print(f"  ! missing: {rel}")

    outdir = ROOT / "varta" / "outputs"
    if outdir.exists():
        print("\nlayers this project produced:")
        for name, title, cmap in OUTPUTS:
            p = outdir / name
            if p.exists():
                preview(p, title, cmap, False)
            else:
                print(f"  ! not generated yet: {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
