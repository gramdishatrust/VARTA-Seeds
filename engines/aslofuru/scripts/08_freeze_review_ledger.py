"""Freeze the review decisions into a content-addressed ledger.

Review decisions in scripts 05 and 07 are keyed by ROW INDEX in
candidates.csv. That is fine until the extractor changes, at which point every
index shifts and 218 hand-made decisions are silently attached to the wrong
sentences. This script converts them to keys derived from the sentence itself,
so a decision follows the claim rather than its position.

Run this BEFORE changing the extractor. Run 09 afterwards to re-apply.
"""
from __future__ import annotations

import csv
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def key(source_file: str, page: str | int, sentence: str) -> str:
    norm = " ".join(sentence.split()).lower()
    raw = f"{source_file}|{page}|{norm}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()[:16]


def main() -> int:
    cands = list(csv.DictReader((ROOT / "data" / "candidates.csv").open(encoding="utf-8")))
    edges = list(csv.DictReader((ROOT / "data" / "edges_extracted.csv").open(encoding="utf-8")))

    # index the accepted edges by their evidence sentence
    by_key: dict[str, dict] = {}
    for e in edges:
        k = key(e["citation"], e["evidence_page"], e["evidence_sentence"])
        by_key[k] = e

    rows, matched, unmatched_accepts = [], 0, []
    for c in cands:
        k = key(c["source_file"], c["page"], c["sentence"])
        edge = by_key.get(k)
        if c["status"] == "accepted" and edge is None:
            # the stored evidence_sentence was truncated to 400 chars, so a
            # long sentence will not hash-match; fall back to prefix matching
            for ek, ev in by_key.items():
                if " ".join(c["sentence"].split()).lower().startswith(
                        ev["evidence_sentence"].lower()[:200]) and \
                        ev["citation"] == c["source_file"]:
                    edge = ev
                    break
            if edge is None:
                unmatched_accepts.append(c["sentence"][:70])
        if edge is not None:
            matched += 1
        rows.append({
            "key": k,
            "source_file": c["source_file"],
            "page": c["page"],
            "status": c["status"],
            "reviewer_note": c["reviewer_note"],
            "edge_subject": edge["subject"] if edge else "",
            "edge_relation": edge["relation"] if edge else "",
            "edge_object": edge["object"] if edge else "",
            "edge_grade": edge["grade"] if edge else "",
            "edge_note": edge["note"] if edge else "",
            "sentence": " ".join(c["sentence"].split()),
        })

    out = ROOT / "data" / "review_ledger.csv"
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    from collections import Counter
    print(f"froze {len(rows)} decisions -> {out.relative_to(ROOT.parent)}")
    print("  status:", dict(Counter(r["status"] for r in rows)))
    print(f"  accepted rows carrying a reconstructed edge: {matched}")
    if unmatched_accepts:
        print(f"  ! {len(unmatched_accepts)} accepted rows lost their edge:")
        for s in unmatched_accepts:
            print("     ", s)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
