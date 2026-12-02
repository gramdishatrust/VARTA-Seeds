import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from varta import site

SITES = [
    ("SKUAST-K Shalimar", 34.1333, 74.8833),
    ("AARC Pahnoo, Shopian", 33.7167, 74.8167),
    ("Bhaderwah", 32.9833, 75.7167),
    ("Qaimoh, Kulgam (low)", 33.6450, 75.0330),
    ("Kadder, Kulgam (mid)", 33.6900, 75.0100),
    ("Manzgam, Kulgam (high)", 33.6100, 75.1300),
]
for name, lat, lon in SITES:
    ctx = site.sample_site(lat, lon, name)
    print(site.score_site(ctx).explain())
    print()
