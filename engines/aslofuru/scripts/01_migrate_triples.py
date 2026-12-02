"""Migrate the 31 flat literature triples into graded, provenanced edges.

The input file (files/literature_triples.csv) has a `confidence_note` column
of free text. Free text cannot be reasoned over. This script converts each
row into an Edge with an explicit EvidenceGrade and a source_held flag, and
applies the citation corrections found while auditing the sources.

Nothing here invents evidence. Where we do not hold a source, the edge is
graded X and contributes zero weight to any score.
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from varta.ontology import EvidenceGrade, Provenance, RelationType  # noqa: E402

SRC_IN = ROOT.parent / "files" / "literature_triples.csv"
OUT = ROOT / "data" / "edges.csv"

# --- Source registry -------------------------------------------------------
# citation -> (grade, source_held, note, correction)
# Region is held separately in REGION below: the seed triples never
# recorded where a study was done, and an unrecorded region must not be
# read as "Kashmir".
SOURCES: dict[str, tuple[EvidenceGrade, bool, str, str]] = {
    "Rehman et al. 2023": (
        EvidenceGrade.B, True,
        "Held as INVENTORY P17. Single district (Kulgam), 3 zones, 2 seasons. "
        "Cultivar x zone is a real contrast; rootstock is not (see confound note).",
        "",
    ),
    "Bashir and Ganai et al. 2023": (
        EvidenceGrade.X, False,
        "SOURCE NOT HELD. The only graft-take paper in the folder is Rabi et al. "
        "(2014), Swat Pakistan (P30), whose rootstock means are MM-106 95.55 pct, "
        "M-26 89.77, M-9 88.88, MM-111 86.66 -- these do NOT match the "
        "94.25/91.49/85.63 in the triples, and Rabi tested no M.27. So this is a "
        "different, unverified source, not a mislabelling of Rabi.",
        "",
    ),
    "Srivastava et al. 2016": (
        EvidenceGrade.X, False,
        "SOURCE NOT HELD. The file 2016_screeningofrootstocks_srivastava.pdf is "
        "actually Wani et al. (2020) -- the filename lies. Reprint requested from "
        "ICAR-CITH Srinagar.",
        "",
    ),
    "Fayaz et al. 2025": (
        EvidenceGrade.C, True,
        "Held. GIS-AHP model output, not field measurement. Adopts the Lone et al. "
        "pairwise matrices verbatim, so it is not an independent weight vector.",
        "",
    ),
    "Mushtaq et al. 2025": (
        EvidenceGrade.C, True,
        "GIS-AHP model output, not field measurement.",
        "CITATION CORRECTED: the source CSV says 'Mushtaq et al. 2025'; the 2025 "
        "suitability paper actually held is Maheen, M. & Romshoo, S.A. (2025). "
        "Mushtaq2962018CJAST43317.pdf is a 2018 paper and a different work.",
    ),
    "Mushtaq et al. 2025 and Fayaz et al. 2025": (
        EvidenceGrade.C, True,
        "Shared AHP factor set across both studies.",
        "CITATION CORRECTED: 'Mushtaq et al. 2025' -> Maheen & Romshoo (2025).",
    ),
    "Rising Kashmir / Greater Kashmir reporting": (
        EvidenceGrade.D, False, "Press reporting. No underlying series seen.", "",
    ),
    "general pomology literature": (
        EvidenceGrade.D, False,
        "Unattributed, so still unscored. But a sourced figure now exists in "
        "the corpus: Sahu et al. (PLOS ONE, file.pdf) give 1,000-1,500 chilling "
        "hours for apple, with chilling hours defined as hours below 7 C. "
        "Replace this edge with that one after reading Sahu's own references.",
        "",
    ),
    "literature gap identified in deep research": (
        EvidenceGrade.D, False,
        "Assertion of ABSENCE, made by us. Not an observation. Kept as a GAP edge.", "",
    ),
    "NC-140 project USA": (
        EvidenceGrade.X, False,
        "No NC-140 primary publication held. The rootstock x location interaction "
        "is well established in that programme but we have not read it here.", "",
    ),
    "PLOS One study": (
        EvidenceGrade.C, True,
        "CORRECTED 2026-09-17. Previously graded D as 'unciteable as written'. "
        "A corpus audit found the paper IS held, as file.pdf: Sahu, N., Saini, "
        "A., Behera, S.K., Sayama, T., Sahu, L., Nguyen, V-T-V. & Takara, K., "
        "'Why apple orchards are shifting to the higher altitudes of the "
        "Himalayas?', PLOS ONE. It attributes the upward shift to changes in "
        "chilling hours, annual rainfall and growing-season temperature, and "
        "computes chilling hours per district.",
        "CITATION RECOVERED: the source was in the folder the whole time under "
        "the filename 'file.pdf' and was missed because the name carries no "
        "information.",
    ),
    "Singh and Patel IIRS-ISRO study": (
        EvidenceGrade.X, False, "Named authors but source not held.", "",
    ),
    "YourStory reporting": (
        EvidenceGrade.D, False, "Trade press about a commercial platform.", "",
    ),
    "NABARD survey 2013": (
        EvidenceGrade.X, False, "Report not held.", "",
    ),
    "Kashmir Media Service reporting": (
        EvidenceGrade.D, False,
        "Opinion-inflected outlet; flagged in the original CSV too.", "",
    ),
    "Fraser 2018 Journal of Peasant Studies": (
        EvidenceGrade.X, False,
        "Peer-reviewed and central to the ICT4D argument, but not held. Obtain it.", "",
    ),
}

REGION: dict[str, str] = {
    'Rehman et al. 2023': 'Kashmir',
    'Bashir and Ganai et al. 2023': 'not stated',
    'Srivastava et al. 2016': 'not stated',
    'Fayaz et al. 2025': 'Kashmir',
    'Mushtaq et al. 2025': 'Kashmir',
    'Mushtaq et al. 2025 and Fayaz et al. 2025': 'Kashmir',
    'Rising Kashmir / Greater Kashmir reporting': 'Kashmir',
    'general pomology literature': 'not stated',
    'literature gap identified in deep research': 'not stated',
    'NC-140 project USA': 'USA',
    'PLOS One study': 'Himalaya',
    'Singh and Patel IIRS-ISRO study': 'Himachal Pradesh',
    'YourStory reporting': 'India',
    'NABARD survey 2013': 'Kashmir',
    'Kashmir Media Service reporting': 'Kashmir',
    'Fraser 2018 Journal of Peasant Studies': 'global',
}


# --- Relation mapping: original free-text relation -> typed relation --------
RELATION_MAP = {
    "performed_best_in": RelationType.PERFORMS_WELL_IN,
    "has_highest_marginal_yield": RelationType.HAS_TRAIT_VALUE,
    "associated_with": RelationType.CONFOUNDED_WITH,
    "has_highest_graft_take_rate": RelationType.HAS_TRAIT_VALUE,
    "has_high_graft_take_rate": RelationType.HAS_TRAIT_VALUE,
    "has_lowest_graft_take_rate": RelationType.HAS_TRAIT_VALUE,
    "more_prone_to": RelationType.SUSCEPTIBLE_TO,
    "chilling_hours_declined_from": RelationType.HAS_TRAIT_VALUE,
    "requires": RelationType.REQUIRES,
    "classified_as": RelationType.SUITABILITY_OF,
    "only_percent_highly_suitable": RelationType.SUITABILITY_OF,
    "percent_unsuitable": RelationType.SUITABILITY_OF,
    "percent_suitable_of_agricultural_area": RelationType.SUITABILITY_OF,
    "depends_on": RelationType.DEPENDS_ON,
    "not_yet_trialed_in": RelationType.GAP,
    "demonstrate": RelationType.DEPENDS_ON,
    "shifting_to": RelationType.HAS_TRAIT_VALUE,
    "suitable zone shrinking_due_to": RelationType.DEPENDS_ON,
    "offers": RelationType.CAPTURES_VALUE_FROM,
    "value_captured_by": RelationType.CAPTURES_VALUE_FROM,
    "entered_since_2019_by": RelationType.CAPTURES_VALUE_FROM,
    "risk_of": RelationType.CAPTURES_VALUE_FROM,
}

CONFOUND_NOTE = (
    "Rootstock is perfectly confounded with planting density in the Rehman "
    "design -- one rootstock per density. No rootstock effect is separable "
    "from density. Recorded as a confound, never as a recommendation."
)


def main() -> int:
    rows_out: list[dict[str, str]] = []
    problems: list[str] = []

    with SRC_IN.open(encoding="utf-8-sig", newline="") as fh:
        for i, row in enumerate(csv.DictReader(fh), start=2):
            src = row["source"].strip()
            rel_raw = row["relation"].strip()
            if src not in SOURCES:
                problems.append(f"line {i}: unregistered source {src!r}")
                continue
            if rel_raw not in RELATION_MAP:
                problems.append(f"line {i}: unmapped relation {rel_raw!r}")
                continue

            grade, held, note, correction = SOURCES[src]
            rel = RELATION_MAP[rel_raw]

            # The rootstock/density rows are an artefact of the study layout,
            # not evidence about rootstocks. Downgrade explicitly.
            if rel is RelationType.CONFOUNDED_WITH:
                grade, note = EvidenceGrade.C, CONFOUND_NOTE

            region = REGION.get(src, "")
            prov = Provenance(citation=src, grade=grade, source_held=held,
                              note=note, correction=correction, region=region)
            errs = prov.validate()
            if errs:
                problems.append(f"line {i}: " + "; ".join(errs))

            rows_out.append({
                "subject": row["subject"].strip(),
                "relation": rel.value,
                "object": row["object"].strip(),
                "value": row["confidence_note"].strip(),
                "citation": src,
                "grade": grade.value,
                "source_held": str(held),
                "note": note,
                "correction": correction,
                "region": region,
                "original_relation": rel_raw,
            })

    if not rows_out:
        print("no rows migrated")
        return 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows_out[0].keys()))
        writer.writeheader()
        writer.writerows(rows_out)

    dist = Counter(r["grade"] for r in rows_out)
    scorable = sum(1 for r in rows_out if r["grade"] in ("A", "B", "C"))
    print(f"wrote {len(rows_out)} edges -> {OUT.relative_to(ROOT.parent)}")
    print("grade distribution:", dict(sorted(dist.items())))
    print(f"scorable (A/B/C): {scorable}   display-only (D/X): {len(rows_out) - scorable}")

    corrected = [r for r in rows_out if r["correction"]]
    if corrected:
        print(f"\ncitation corrections applied to {len(corrected)} edges")
    if problems:
        print(f"\n{len(problems)} provenance problems:")
        for p in problems:
            print("  -", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
