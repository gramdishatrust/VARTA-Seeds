import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from varta import surface as S

grid = S.make_grid(0.0025)
stack = S.load_layers(grid)
for name, w in (("Maheen", S.MAHEEN), ("Lone/Fayaz", S.LONE)):
    r = S.boundary_fragility(stack, w)
    print(f"{name}")
    print(f"  mean |LS shift| crisp -> fuzzy : {r['mean_abs_ls_shift']:.3f}")
    print(f"  pixels changing class          : {r['class_changed']:.1%}")
    print("  crisp " + "  ".join(f"S{k} {v:.1%}" for k,v in r['crisp_shares'].items()))
    print("  fuzzy " + "  ".join(f"S{k} {v:.1%}" for k,v in r['fuzzy_shares'].items()))
    print()
