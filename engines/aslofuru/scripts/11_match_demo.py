import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from varta import kg, match, site

edges = kg.load_all()
# NOTE: these coordinates are approximate town centroids chosen by me, not the
# GPS given in any paper. Elevation ordering therefore does not reproduce
# Rehman's low/mid/high zones -- see PROGRESS.md.
ctx = site.sample_site(33.6900, 75.0100, "Kadder, Kulgam (approx.)")
for cand in ["Ambri", "Maharaji", "Red Delicious", "MM.106", "M.9"]:
    print(match.match(edges, cand, ctx).explain())
    print()
