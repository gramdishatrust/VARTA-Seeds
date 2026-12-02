"""Re-apply the frozen review decisions to freshly extracted candidates.

Three outcomes per new candidate:

  reused    the sentence was reviewed before and the entity pair still agrees
            with what was recorded -> decision carries over unchanged
  recheck   the sentence was reviewed before, but clause splitting changed the
            entity pair -> the old decision may no longer describe this row
  new       the sentence was not in the previous run

And, most importantly, it reports **lost accepts**: sentences that were
accepted before and that the new extractor no longer emits at all. A filter
that improves precision by discarding real evidence is not an improvement, and
that number is the only way to see it.
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

sys.path.insert(0, str(ROOT / "scripts"))
from importlib import import_module  # noqa: E402

freeze = import_module("08_freeze_review_ledger")
key = freeze.key


#: Candidates that only appeared AFTER the extractor fixes, reviewed the same
#: way. Keyed by content hash, so they survive further re-extraction.
#: key -> (subject, relation, object, grade, note)
NEW_ACCEPT: dict[str, tuple] = {
    # The heading-stripping fix changed this sentence's hash, so it arrived as
    # "new" rather than reused. It is the same claim, accepted in Stage 6.
    "c46701443a68e602": (
        "MM.106", "has_trait_value",
        "leaf phosphorus 0.20/0.19% vs M.9 0.18/0.17%", "B",
        "[Kashmir] IJCMAS 2018, significant, two seasons. Recovered after the "
        "heading-strip fix -- 'Results and Discussion Phosphorous ...' had been "
        "rejected wholesale as a section heading."),
    # Recovered after the CLAIM_VERB fix ("seem" had required an s/ed suffix,
    # so "seem to be the major reasons" never matched). Accepted in Stage 6.
    "87a3719697abf6c0": (
        "Kashmir apple sector", "gap",
        "no suitable pollinizer varieties, spring frost damage, disease "
        "susceptibility, no late-blooming varieties", "C",
        "[Kashmir] Constraint statement. NOTE: extracted from "
        "2016_screeningofrootstocks_srivastava.pdf, which is actually Wani et "
        "al. (2020) -- the filename lies."),
}


def main() -> int:
    ledger = {r["key"]: r for r in csv.DictReader(
        (ROOT / "data" / "review_ledger.csv").open(encoding="utf-8"))}
    cands = list(csv.DictReader(
        (ROOT / "data" / "candidates.csv").open(encoding="utf-8")))

    seen_keys: set[str] = set()
    outcome = Counter()
    edges, rechecks, news = [], [], []

    for c in cands:
        k = key(c["source_file"], c["page"], c["sentence"])
        prior = ledger.get(k)
        if prior is None:
            if k in NEW_ACCEPT:
                subj, rel, obj, grade, note = NEW_ACCEPT[k]
                outcome["new (reviewed, accepted)"] += 1
                c["status"], c["reviewer_note"] = "accepted", note
                edges.append({
                    "subject": subj, "relation": rel, "object": obj,
                    "value": c["numbers"], "citation": c["source_file"],
                    "grade": grade, "source_held": "True", "note": note,
                    "correction": "", "original_relation": c["relation"],
                    "evidence_page": c["page"],
                    "evidence_sentence": " ".join(c["sentence"].split())[:400],
                })
                continue
            outcome["new (needs review)"] += 1
            c["status"], c["reviewer_note"] = "unreviewed", ""
            news.append(c)
            continue
        seen_keys.add(k)

        if prior["status"] == "rejected":
            outcome["reused (rejected)"] += 1
            c["status"], c["reviewer_note"] = "rejected", prior["reviewer_note"]
            continue

        # Accepted before. The acceptance was a judgement about the SENTENCE,
        # not about the extractor's auto-pair -- the reviewer read the source
        # page and wrote the subject/relation/object by hand. So a changed
        # auto-pair does not invalidate the edge; it is only noted, because it
        # tells us the pairing heuristic moved.
        subj = prior["edge_subject"].lower()
        pair = f"{c['entity_a']} {c['entity_b']}".lower()
        pair_changed = bool(subj) and subj.split()[0] not in pair
        outcome["reused (accepted, pair moved)" if pair_changed
                else "reused (accepted)"] += 1
        c["status"] = "accepted"
        c["reviewer_note"] = prior["reviewer_note"]
        note = prior["edge_note"]
        if pair_changed:
            note += (f" | extractor pair moved to {c['entity_a']}/{c['entity_b']} "
                     "after the clause fix; the hand-written subject stands.")
            rechecks.append(c)
        edges.append({
            "subject": prior["edge_subject"], "relation": prior["edge_relation"],
            "object": prior["edge_object"], "value": c["numbers"],
            "citation": c["source_file"], "grade": prior["edge_grade"],
            "source_held": "True", "note": note, "correction": "",
            "original_relation": c["relation"], "evidence_page": c["page"],
            "evidence_sentence": " ".join(c["sentence"].split())[:400],
        })

    lost = [r for k, r in ledger.items()
            if r["status"] == "accepted" and k not in seen_keys]

    with (ROOT / "data" / "candidates.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(cands[0].keys()))
        w.writeheader()
        w.writerows(cands)

    with (ROOT / "data" / "edges_extracted.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(edges[0].keys()))
        w.writeheader()
        w.writerows(edges)

    print(f"{len(cands)} candidates after the fixes (was 218)")
    for k2, v in outcome.most_common():
        print(f"  {v:4}  {k2}")
    print(f"\nedges carried over: {len(edges)} (was 74)")
    print(f"LOST ACCEPTS -- previously accepted, no longer extracted: {len(lost)}")
    for r in lost:
        print(f"  - [{r['edge_grade']}] {r['edge_subject']} {r['edge_relation']} "
              f"{r['edge_object'][:60]}")
        print(f"      {r['sentence'][:150]}")
    if rechecks:
        print(f"\nNEEDS RECHECK ({len(rechecks)}):")
        for c in rechecks:
            print(f"  - {c['entity_a']}/{c['entity_b']}: {c['reviewer_note'][:110]}")
    if news:
        print(f"\nNEW, unreviewed ({len(news)}):")
        for c in news[:40]:
            print(f"  - [{c['relation']}] {c['entity_a']}/{c['entity_b']}  "
                  f"{c['source_file'][:24]} p{c['page']}")
            print(f"      {' '.join(c['sentence'].split())[:150]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
