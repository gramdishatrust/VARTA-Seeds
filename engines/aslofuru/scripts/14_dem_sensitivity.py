import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from varta import surface as S

grid = S.make_grid(0.0025)
stacks = {}
for label, d in (("Copernicus", "dem"), ("SRTM", "dem_srtm"),
                 ("NASADEM", "dem_nasadem")):
    stacks[label] = S.load_layers(grid, dem_dir=d)
    st = stacks[label]
    print(f"{label:<11} elev mean {np.nanmean(st.elevation):7.1f} m   "
          f"slope mean {np.nanmean(st.slope):5.2f} deg   "
          f"slope p95 {np.nanpercentile(st.slope,95):5.2f} deg")

print("\npairwise differences (valid pixels only):")
keys = list(stacks)
for i in range(len(keys)):
    for j in range(i+1, len(keys)):
        a, b = stacks[keys[i]], stacks[keys[j]]
        de = a.elevation - b.elevation
        ds = a.slope - b.slope
        da = (a.aspect - b.aspect + 180) % 360 - 180
        print(f"  {keys[i]:<11} vs {keys[j]:<11} "
              f"elev MAE {np.nanmean(np.abs(de)):6.2f} m   "
              f"slope MAE {np.nanmean(np.abs(ds)):5.2f} deg   "
              f"aspect MAE {np.nanmean(np.abs(da)):5.1f} deg")

print("\nsuitability class under each DEM (Maheen weights):")
classes = {}
for label, st in stacks.items():
    c = S.to_class(S.overlay(S._classify(st), S.MAHEEN))
    classes[label] = c
    sh = S.class_shares(c)
    print(f"  {label:<11} " + "  ".join(f"S{k} {v:.1%}" for k, v in sh.items()))

ref = classes["Copernicus"]
valid = ~np.isnan(ref)
print("\nclass agreement with Copernicus:")
for label in ("SRTM", "NASADEM"):
    same = (classes[label] == ref) & valid
    print(f"  {label:<11} {float(same.sum())/valid.sum():.1%} identical")
stack3 = np.stack([classes[k] for k in keys])
unan = (np.nanmax(stack3, axis=0) == np.nanmin(stack3, axis=0)) & valid
print(f"  all three agree: {float(unan.sum())/valid.sum():.1%}")
