"""Human review pass over the rootstock candidates, and merge into the graph.

Each decision below was made by reading the extracted sentence against the
source PDF page. The decision table is the review record -- it is data, not
code, and it is meant to be argued with.

Grading applied here:
  A  multi-site AND multi-year replicated trial (NC-140 programme)
  B  single peer-reviewed field or nursery trial, source held
  C  review article, extension document or institutional report -- real, but
     not a primary trial result
  (reject) no claim, wrong entity pairing, or the subject is missing

Note on geography: several accepted edges are NOT from Kashmir (Rabi 2014 is
Swat, Pakistan; NC-140 and Lawrence are USA). They are graded on study quality
and carry an explicit `region` note, because transferring a rootstock result
across climates is exactly the inference this project should not make silently.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from varta.ontology import EvidenceGrade as G  # noqa: E402

# idx -> (accept?, subject, relation, object, grade, region, note)
DECISIONS: dict[int, tuple] = {
    1:  (False, "", "", "", None, "", "polarity trap: 'resistance breakdown ... 100 percent mortality'. The pathogen is not named in the sentence, so the claim cannot be stated."),
    2:  (False, "", "", "", None, "", "background list of drought-tolerant rootstocks, hedged ('may serve')"),
    3:  (False, "", "", "", None, "", "methods description of another study, no result"),
    4:  (True, "Geneva series", "resistant_to", "fire blight", G.C, "USA", "secondary: review cites Robinson & Aldwinckle (2003), which we do not hold"),
    5:  (True, "M.26", "has_trait_value", "fruit red colour (highest among rootstocks)", G.B, "USA", "Lawrence 2025, 17-year trial, F=5.6 P<=0.0001"),
    6:  (True, "M.26", "has_trait_value", "fruit red colour higher than G.210", G.B, "USA", "Lawrence 2025, F=2.4 P<=0.05"),
    7:  (True, "G.41", "performs_well_in", "vigour vs G.11 (fills space, reaches top wire)", G.B, "USA", "Lawrence 2025, cultivars Empire/Delicious/Honeycrisp"),
    8:  (True, "M.9", "has_trait_value", "below-average vigour stability across sites", G.A, "USA", "Marini 2020, NC-140 multi-site multi-year. Applies to M.26, V.1 and all five M.9 clones. THE key edge: rootstock x site interaction is measured, not assumed."),
    9:  (False, "", "", "", None, "", "entity error: 'Lal Ambri' is a distinct cultivar, matched to 'Ambri'"),
    10: (True, "MM.106", "has_trait_value", "maximum plant height (vs minimum on M.9)", G.B, "Kashmir", "Bhat et al. 2018, CJAST 28(2)"),
    11: (False, "", "", "", None, "", "entity error: Lal Ambri matched to Ambri"),
    12: (False, "", "", "", None, "", "entity error: Lal Ambri matched to Ambri"),
    13: (True, "MM.106", "has_trait_value", "highest fruit yield (cultivar Akbar)", G.B, "Kashmir", "Bhat et al. 2018"),
    14: (False, "", "", "", None, "", "entity error: Lal Ambri matched to Ambri"),
    15: (True, "MM.106", "has_trait_value", "maximum fruit TSS vs M.9", G.B, "Kashmir", "Bhat et al. 2018"),
    16: (True, "MM.106", "has_trait_value", "maximum fruit sugars vs M.9", G.B, "Kashmir", "Bhat et al. 2018"),
    17: (False, "", "", "", None, "", "pairing crosses two clauses (Firdous on M-9 / Lal Ambri on semi-dwarfing)"),
    18: (True, "Crab apple seedling", "performs_well_in", "graft take with cultivar Gala Must", G.B, "Swat, Pakistan", "Rabi et al. 2014 -- recommended interaction"),
    19: (False, "", "", "", None, "", "table legend, not a claim"),
    20: (True, "MM.106", "has_trait_value", "graft take 95.55% (M.26 89.77, M.9 88.88, MM.111 86.66, crab 75.10)", G.B, "Swat, Pakistan", "Rabi et al. 2014. SUPERSEDES the unverified 'Bashir and Ganai 2023' graft-take edges -- these are the held, checkable numbers."),
    21: (True, "Crab apple seedling", "has_trait_value", "sapling growth 122.65 cm with Gala Must", G.B, "Swat, Pakistan", "Rabi et al. 2014"),
    22: (True, "Crab apple seedling", "has_trait_value", "scion diameter 11.04 mm with Gala Must", G.B, "Swat, Pakistan", "Rabi et al. 2014"),
    23: (True, "Crab apple seedling", "has_trait_value", "138.45 leaves per plant with Gala Must", G.B, "Swat, Pakistan", "Rabi et al. 2014"),
    24: (False, "", "", "", None, "", "pairing wrong: the claim is about cultivars, M.9 is the common rootstock"),
    25: (True, "M.9", "performs_well_in", "highest yield with Mikado canopy", G.C, "not stated", "Rafiya Mushtaq thesis, literature-review section -- secondary"),
    26: (False, "", "", "", None, "", "secondary; the 65.9% fruit set belongs to the cultivar, not the rootstock"),
    27: (True, "MM.106", "performs_well_in", "highest fruit set, yield and productivity (as EMLA-106)", G.C, "not stated", "Rafiya Mushtaq thesis, secondary citation of Chauhan & Sharma 2008"),
    28: (False, "", "", "", None, "", "secondary, author and year incomplete in the sentence"),
    29: (True, "M.26", "susceptible_to", "fire blight, woolly apple aphid, crown and root rot, burrknots", G.C, "USA/Canada", "review citing Cline & Gardner 2009. Also notes weak graft unions with Honeycrisp."),
    30: (False, "", "", "", None, "", "methods list of what was tested, no result"),
    31: (True, "G.11", "susceptible_to", "woolly apple aphid and apple replant disease", G.C, "USA", "review article. Same sentence: Geneva rootstocks generally resistant to fire blight and tolerant of Phytophthora -- so G.11 is a documented exception."),
    32: (False, "", "", "", None, "", "describes B.10 parentage, not a trait claim about B.9"),
    33: (True, "M.9", "has_trait_value", "lower cumulative yield efficiency than G.935 (Fuji, Gala)", G.C, "Italy", "secondary: review cites Dallabetta et al. 2021, five-year study"),
    34: (True, "MM.106", "has_trait_value", "leaf phosphorus 0.20/0.19% vs M.9 0.18/0.17%", G.B, "Kashmir", "IJCMAS 2018, significant, two seasons"),
    35: (True, "MM.106", "has_trait_value", "leaf potassium 1.52/1.54% vs M.9 1.46/1.50%", G.B, "Kashmir", "IJCMAS 2018, significant"),
    36: (True, "MM.106", "has_trait_value", "leaf magnesium 0.29% vs M.9", G.B, "Kashmir", "IJCMAS 2018, significant"),
    37: (True, "MM.106", "has_trait_value", "fruit yield 16.55 and 20.19 kg/tree vs M.9 13.79 and 18.65", G.B, "Kashmir", "IJCMAS 2018, two seasons"),
    38: (True, "M.9", "has_trait_value", "yield efficiency 0.24/0.25 kg/cm2, highest among rootstocks", G.B, "Kashmir", "IJCMAS 2018. Read WITH edge 37: MM.106 yields more per tree, M.9 more per unit trunk area. The two are not in conflict and a recommendation must say which one the grower is optimising."),
    39: (True, "MM.106", "has_trait_value", "productivity 62.69 t/ha (Oregon Spur) vs M.9 53.18 t/ha", G.C, "Kashmir", "ICAR-CITH Annual Report 2024 -- institutional report, not a peer-reviewed trial"),
    40: (False, "", "", "", None, "", "extension bullet; 'hail' pairing is spurious"),
    41: (True, "M.9", "susceptible_to", "woolly aphid and fire blight; forms burr knots, prone to suckering", G.C, "Kashmir", "SKUAST-K Package of Practices (High Density Apple). Extension guidance, not a trial -- but it is the official local advice, which is precisely what a nursery counter should be conveying and often is not."),
    42: (False, "", "", "", None, "", "subject rootstock not captured in the sentence -- unusable without it"),
    43: (False, "", "", "", None, "", "about scab-resistant cultivars derived from Malus floribunda, not crab apple as a rootstock"),
    44: (False, "", "", "", None, "", "same as 43"),
}

ROOTSTOCKS = {"MM.111", "MM.106", "M.9", "M.26", "M.27", "M.7", "M.4", "B.9",
              "G.11", "G.41", "Geneva series", "Crab apple seedling", "CITH-ARS"}


def main() -> int:
    rows = list(csv.DictReader((ROOT / "data" / "candidates.csv").open(encoding="utf-8")))
    cands = [r for r in rows
             if r["entity_a"] in ROOTSTOCKS or r["entity_b"] in ROOTSTOCKS]

    if len(cands) != len(DECISIONS):
        print(f"WARNING: {len(cands)} candidates but {len(DECISIONS)} decisions. "
              "The extractor output changed -- re-review before trusting this.")
        return 1

    out, accepted = [], 0
    for i, cand in enumerate(cands, start=1):
        accept, subj, rel, obj, grade, region, note = DECISIONS[i]
        cand["status"] = "accepted" if accept else "rejected"
        cand["reviewer_note"] = note
        rows_idx = rows.index(cand)
        rows[rows_idx] = cand
        if not accept:
            continue
        accepted += 1
        out.append({
            "subject": subj, "relation": rel, "object": obj,
            "value": cand["numbers"],
            "citation": cand["source_file"],
            "grade": grade.value, "source_held": "True",
            "note": f"[{region}] {note}",
            "correction": "",
            "original_relation": cand["relation"],
            "evidence_page": cand["page"],
            "evidence_sentence": " ".join(cand["sentence"].split())[:400],
        })

    # persist the review decisions back onto the candidate file
    with (ROOT / "data" / "candidates.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    out_path = ROOT / "data" / "edges_extracted.csv"
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)

    from collections import Counter
    print(f"reviewed {len(cands)} rootstock candidates")
    print(f"  accepted {accepted}  rejected {len(cands) - accepted}  "
          f"({accepted / len(cands):.0%} acceptance)")
    print("  grades:", dict(sorted(Counter(r['grade'] for r in out).items())))
    print("  regions:", dict(Counter(r['note'].split(']')[0].lstrip('[') for r in out).most_common()))
    print(f"-> {out_path.relative_to(ROOT.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
