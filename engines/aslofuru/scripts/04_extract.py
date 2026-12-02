import sys, time
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from varta import extract

CORPUS = ROOT.parent / "project papers"
pdfs = sorted(p for p in CORPUS.rglob("*.pdf"))
print(f"corpus: {len(pdfs)} PDFs under {CORPUS.name}/")

all_c, unreadable, t0 = [], [], time.time()
for i, p in enumerate(pdfs, 1):
    c = extract.extract_pdf(p)
    if not c:
        unreadable.append(p.name)
    all_c.extend(c)
    if i % 20 == 0:
        print(f"  {i}/{len(pdfs)} ... {len(all_c)} candidates")

out = ROOT / "data" / "candidates.csv"
extract.write_candidates(all_c, out)
print(f"\n{len(all_c)} candidates from {len(pdfs)-len(unreadable)} PDFs "
      f"in {time.time()-t0:.0f}s -> data/candidates.csv")
print("\nby relation:", dict(Counter(c.relation for c in all_c).most_common()))
print("\ntop entity pairs:")
for (a, b), n in Counter((c.entity_a, c.entity_b) for c in all_c).most_common(12):
    print(f"  {n:4}  {a} / {b}")
print(f"\nwith numeric values: {sum(1 for c in all_c if c.numbers)}")
print(f"PDFs yielding nothing: {len(unreadable)}")
