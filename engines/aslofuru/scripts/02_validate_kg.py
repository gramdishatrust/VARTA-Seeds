import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from varta import kg

edges = kg.load_edges()
g = kg.build(edges)
print(kg.report(edges, g).summary())
