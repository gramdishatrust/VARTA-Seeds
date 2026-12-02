import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from varta import kg, score

edges = kg.load_edges()

CULTIVARS = ["Redlum Gala", "Red Velox", "Super Chief"]
ROOTSTOCKS = ["M.9 rootstock", "M.26 rootstock", "M.27 rootstock",
              "MM.106 rootstock", "MM.111 rootstock", "B.9 rootstock",
              "EMLA-106 rootstock", "Geneva-series rootstocks"]

print("=" * 70)
print("COVERAGE -- what can the system actually speak to?")
print("=" * 70)
cov = score.coverage(edges, CULTIVARS + ROOTSTOCKS)
for name, verdict in cov.items():
    print(f"  {name:28} {verdict.value}")
from collections import Counter
print("\n ", dict(Counter(v.value for v in cov.values())))

print("\n" + "=" * 70)
print("WORKED EXAMPLES")
print("=" * 70)
for cand, site in [("Redlum Gala", "Qaimoh"), ("M.9 rootstock", ""),
                   ("MM.106 rootstock", ""), ("Geneva-series rootstocks", "")]:
    print()
    print(score.score_candidate(edges, cand, site).explain())
