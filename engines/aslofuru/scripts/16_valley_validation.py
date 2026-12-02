import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from varta import surface as S

grid = S.make_grid(0.0025)
stack = S.load_layers(grid)
mask = S.valley_mask(grid)
print(f"Valley districts cover {mask.sum():,} of {mask.size:,} px "
      f"({mask.mean():.1%} of the bbox)")
print(f"  bbox   median elevation {np.nanmedian(stack.elevation):.0f} m")
print(f"  valley median elevation {np.nanmedian(stack.elevation[mask]):.0f} m\n")

cls = S.to_class(S.overlay(S._classify(stack), S.MAHEEN))
for label, m in (("bbox", ~np.isnan(cls)), ("valley districts", mask & ~np.isnan(cls))):
    sh = {k: float((cls[m] == k).mean()) for k in (1, 2, 3, 4)}
    print(f"{label:<17} " + "  ".join(f"S{k} {v:5.1%}" for k, v in sh.items()))
print(f"{'Maheen published':<17} S1 15.0%  S2 34.0%  S3 25.0%  S4 26.0%")

print("\nS1 elevation, valley districts only:")
m = mask & (cls == 1)
e = stack.elevation[m]
print(f"  median {np.median(e):.0f} m   IQR {np.percentile(e,25):.0f}-{np.percentile(e,75):.0f} m")
print("  Maheen reports S1 land sits mostly 1,650-1,750 m")

cmp = S.compare(stack, S.MAHEEN, S.LONE, "Maheen", "Lone/Fayaz")
d = cmp.disagreement
mv = mask & ~np.isnan(d)
print(f"\nDisagreement within the Valley districts: "
      f"{float((d[mv]>0).mean()):.1%} of pixels differ by >=1 class")
