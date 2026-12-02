import sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from varta import surface as S

t0 = time.time()
grid = S.make_grid(0.0025)
print(f"grid {grid.width} x {grid.height} @ 0.0025 deg (~230 m)")
stack = S.load_layers(grid)
print(f"layers loaded in {time.time()-t0:.0f}s; valid pixels "
      f"{int(stack.valid.sum()):,} of {stack.valid.size:,}")

print("\nweights (renormalised over the six mappable factors):")
print(f"  {'factor':<13} {'Maheen':>8} {'Lone/Fayaz':>11}  ratio")
for f in S.FACTORS:
    m, l = S.MAHEEN[f], S.LONE[f]
    print(f"  {f:<13} {m:>8.3f} {l:>11.3f}  {m/l:>5.1f}x")

cmp = S.compare(stack, S.MAHEEN, S.LONE, "Maheen", "Lone/Fayaz")
for label, cls in (("Maheen", cmp.class_a), ("Lone/Fayaz", cmp.class_b)):
    sh = S.class_shares(cls)
    print(f"\n{label} class shares: " +
          "  ".join(f"S{k} {v:.1%}" for k, v in sh.items()))

d = cmp.disagreement
valid = ~np.isnan(d)
print(f"\nDISAGREEMENT (absolute class difference):")
for k in (0, 1, 2, 3):
    print(f"  {k} class(es): {float((d[valid]==k).mean()):.1%}")
print(f"  mean |LS difference| = {np.nanmean(np.abs(cmp.delta)):.3f}")

out = ROOT / "outputs"
S.write_raster(out/"ls_maheen.tif", cmp.ls_a, grid)
S.write_raster(out/"ls_lone_fayaz.tif", cmp.ls_b, grid)
S.write_raster(out/"class_maheen.tif", cmp.class_a, grid)
S.write_raster(out/"class_lone_fayaz.tif", cmp.class_b, grid)
S.write_raster(out/"disagreement.tif", d, grid)
print(f"\nwrote 5 rasters -> outputs/  ({time.time()-t0:.0f}s total)")
