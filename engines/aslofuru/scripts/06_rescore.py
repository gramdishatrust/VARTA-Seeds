import sys
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from varta import kg, score

ROOTSTOCKS = ["M.9", "M.26", "M.27", "MM.106", "MM.111", "B.9",
              "G.11", "G.41", "Geneva series", "Crab apple seedling"]

for label, edges in [("SEED ONLY", kg.load_edges()), ("SEED + REVIEWED", kg.load_all())]:
    g = kg.build(edges)
    r = kg.report(edges, g)
    print("=" * 66)
    print(label)
    print("=" * 66)
    print(r.summary().split("sources NOT held")[0].rstrip())
    cov = score.coverage(edges, ROOTSTOCKS)
    print("rootstock verdicts:", dict(Counter(v.value for v in cov.values())))
    print()

edges = kg.load_all()
print("=" * 66)
print("WORKED EXAMPLES AFTER REVIEW")
print("=" * 66)
for c in ["M.9", "MM.106", "M.26", "G.11"]:
    print()
    print(score.score_candidate(edges, c).explain())
