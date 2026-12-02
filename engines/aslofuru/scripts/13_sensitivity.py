import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from varta import surface as S

grid = S.make_grid(0.005)   # ~460 m: Monte Carlo needs many passes
stack = S.load_layers(grid)
print(f"grid {grid.width}x{grid.height}, {int(stack.valid.sum()):,} valid px\n")

for name, w in (("Maheen", S.MAHEEN), ("Lone/Fayaz", S.LONE)):
    for sigma in (0.10, 0.20, 0.30):
        t0 = time.time()
        r = S.monte_carlo(stack, w, sigma=sigma, n=200)
        print(f"{name:<11} sigma={sigma:.0%}  ({time.time()-t0:.0f}s)")
        for k in (1, 2, 3, 4):
            lo, hi = r["share_range"][k]
            print(f"    S{k}  {r['share_mean'][k]:6.1%}  sd {r['share_sd'][k]:5.1%}"
                  f"   range {lo:.1%}-{hi:.1%}")
        print(f"    pixels that EVER changed class: {r['pixels_ever_flipped']:.1%}"
              f"   changed in >half of draws: {r['pixels_flipped_often']:.1%}\n")
