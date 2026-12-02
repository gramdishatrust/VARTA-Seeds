"""Human review of the remaining 174 candidates (everything but rootstocks).

Same protocol as 05: each candidate read against its source page, accepted with
an explicit grade or rejected with a reason. Rejections are categorised so the
failure profile can be reported rather than just the acceptance rate.

Indices are row positions in data/candidates.csv (0-based), which is stable as
long as 04_extract.py is not re-run. The script checks that before writing.
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from varta.ontology import EvidenceGrade as G  # noqa: E402

# idx -> (subject, relation, object, grade, region, note)
ACCEPT: dict[int, tuple] = {
    # ---- scab and disease reaction of named cultivars -------------------
    33: ("Kashmir-bred cultivars", "gap", "scab race susceptibility unknown (Lal Ambri, Gulshan, Shreen, Firdous, Akbar, Shalimar 1, Shalimar 2)", G.C, "Kashmir",
         "An explicit statement of absence in a peer-reviewed paper. Directly relevant: these are state-bred cultivars sold to growers with no published race-level reaction."),
    37: ("Ambri", "susceptible_to", "all four scab races (0), (1), (2), (1,2) -- with Cox Orange Pippin, Gala, Gulshan, Lal Ambri, Red Delicious, Red Gold, Spartan", G.B, "Kashmir",
         "The strongest scab result in the corpus. Eight commercially grown cultivars susceptible to every race present."),
    34: ("Golden Delicious", "susceptible_to", "isolates breaching resistance gene Rvi1 (also Royal Gala)", G.B, "Kashmir",
         "Resistance gene already defeated in the field."),
    36: ("Red Delicious", "susceptible_to", "scab -- Kashmir belt dominated by Red/Golden/Star Crimson/Royal Delicious, pathogen adapted to these", G.C, "Kashmir",
         "Monoculture as the mechanism for resistance breakdown."),
    155: ("Red Delicious", "susceptible_to", "scab (Firdous and Shireen resistant, Golden Delicious moderately resistant, Oregon Spur and Red Delicious susceptible)", G.C, "Kashmir",
          "ICAR-CITH Annual Report 2024. Gives a four-level ranking across locally relevant cultivars."),
    175: ("Ambri", "susceptible_to", "apple scab (with Vista Bella and Red Delicious; Florina, Prima, White Dotted Red resistant)", G.B, "Kashmir",
          "Challenge-inoculation transcriptome study -- resistance/susceptibility assigned by phenotype, not assumed."),
    176: ("Maharaji", "resistant_to", "apple scab (White Dotted Red)", G.B, "Kashmir",
          "Same study. Maharaji is a Kashmir heritage cultivar and is scab-resistant."),
    209: ("Maharaji", "resistant_to", "apple scab -- long established in Kashmir valley", G.C, "Kashmir",
          "Background assertion in a germplasm screening paper."),
    184: ("Fuji", "susceptible_to", "apple scab", G.B, "not stated",
          "Stated repeatedly as the premise of a marker-assisted introgression study."),
    157: ("Red Delicious", "susceptible_to", "apple scab", G.C, "Kashmir",
          "From a cited publication title in the CITH annual report."),
    145: ("CITH Priame", "resistant_to", "apple scab (Prima x Ambri; also CITH-Pride, CITH Pritor)", G.C, "Kashmir",
          "SUBJECT CORRECTED during review: first entered as 'Ambri', which credited Ambri with resistance it does not have -- the resistance comes from Prima. Ambri itself is susceptible to all four races. A nursery marketing 'CITH Ambri' lines could make exactly this slip."),
    146: ("CITH-ARS", "resistant_to", "apple scab -- six elite hybrids developed with improved scab resistance, quality and yield", G.C, "Kashmir",
          "ICAR-CITH Annual Report 2024, no trial data given."),
    171: ("Golden Delicious", "susceptible_to", "mite damage (Red Delicious builds higher mite populations but suffers less)", G.C, "Kashmir",
          "SKUAST-K Package of Practices. A useful counter-intuitive case: pest population and pest damage rank differently."),
    136: ("Golden Delicious", "susceptible_to", "infection-related loss of fruit weight, diameter and length (most sensitive; Red Delicious least)", G.C, "Kashmir",
          "ICAR-CITH Annual Report 2024."),

    # ---- graft take and nursery-stage traits by cultivar ----------------
    47: ("Gala Must", "has_trait_value", "graft take 91.10% (Royal Gala 87.55, Mondial Gala 85.77)", G.B, "Swat, Pakistan",
         "Rabi et al. 2014. Cultivar effect on graft take, distinct from the rootstock effect."),
    48: ("Spartan", "has_trait_value", "graft take 83.55%, lowest of the cultivars tested", G.B, "Swat, Pakistan", "Rabi et al. 2014"),
    49: ("Gala Must", "has_trait_value", "sapling growth 107.97 cm (Treco Gala 105.43, Mondial Gala 101.71)", G.B, "Swat, Pakistan", "Rabi et al. 2014"),
    53: ("MM.106", "susceptible_to", "root rot -- Gala Must on MM.106 recommended ONLY where root rot is absent", G.B, "Swat, Pakistan",
         "The conditional matters more than the recommendation. A counter that passes on 'MM.106 gives the best graft take' without the root-rot caveat is giving advice that inverts in humid sites."),

    # ---- cultivar x zone and yield -------------------------------------
    39: ("Redlum Gala", "has_trait_value", "fancy grade 1.60 kg/tree in Qaimoh (lowest); Red Velox 5.17 kg/tree in Kadder (highest), both D2 1333/ha", G.B, "Kashmir",
         "Rehman et al. 2023. Zone contrast is real here; only the rootstock dimension is confounded."),
    38: ("Super Chief", "has_trait_value", "lowest mean yield/tree, Qaimoh low zone, D1 system (highest was Red Velox in Kadder mid zone)", G.B, "Kashmir", "Rehman et al. 2023"),
    217: ("Super Chief", "has_trait_value", "yield 15.60 and 15.27 kg/tree over two seasons (Red Chief 17.53 and 17.10)", G.B, "Kashmir",
          "Two full seasons, both cultivars measured side by side."),
    173: ("Red Delicious", "has_trait_value", "Camspur: 3.74 fruits/cluster, 65.15% fruit set, yield 2.66 kg/tree, yield efficiency 1.03 kg/cm2 -- highest of the cultivars tested", G.B, "Kashmir", "S-9-5-58-422"),
    13: ("Red Velox", "performs_well_in", "yield efficiency on EMLA 111 (semi-vigorous, upright habit)", G.B, "not stated", "Chauhan 2026"),
    71: ("Super Chief", "performs_well_in", "quality parameters (Golden Clone B gave the highest yield, 10 Mt/ha)", G.C, "Kashmir", "Rafiya Mushtaq thesis, abstract"),
    87: ("Super Chief", "has_trait_value", "yield 2.45 kg/tree (Golden Clone B 4.95, Gala Red Lum 2.43, Fuji Zehn Aztec 2.05)", G.C, "Kashmir",
         "Rafiya Mushtaq thesis. Young trees -- absolute yields are not comparable with mature-orchard figures."),
    91: ("Super Chief", "has_trait_value", "average fruit weight 193.99 g (Golden Clone B 159.70 g)", G.C, "Kashmir", "Rafiya Mushtaq thesis"),
    94: ("Super Chief", "has_trait_value", "TSS/acid ratio 70.34 (Gala Red Lum 44.96, Fuji Zehn Aztec 39.03)", G.C, "Kashmir", "Rafiya Mushtaq thesis"),
    213: ("Super Chief", "has_trait_value", "TSS 14.12 oBrix; Gala Red Lum juice content 71.54% (lowest both in Golden Clone B, 65.23% and 11.37 oBrix)", G.C, "Kashmir",
          "The peer-reviewed version of the thesis result. NOTE: the thesis reports this TSS as 4.12 in one table -- 14.12 is correct, provable from the TSS/acid ratio."),
    211: ("Super Chief", "has_trait_value", "fruit length 65.69 mm, maximum (Fuji Zhen Aztec 56.55 mm, minimum)", G.C, "Kashmir", "skuastjr-25-2-005"),
    81: ("Fuji", "has_trait_value", "TCSA 4.70 cm2, maximum (Gala Red Lum 3.72, Super Chief Sandidge 4.05)", G.C, "Kashmir",
         "DATA ERROR IN SOURCE: the sentence says Gala Red Lum 'followed by' Super Chief, but 4.05 > 3.72. The two values appear transposed. Recorded so the error is visible, not propagated."),
    72: ("M.9", "has_trait_value", "Fuji on M.9 NAKBAT337: smallest TCSA, highest yield efficiency", G.C, "not stated", "secondary citation of a 1991 study, via the Rafiya Mushtaq thesis"),
    55: ("Red Delicious", "has_trait_value", "maximum fruit weight 182.63 g", G.C, "Kashmir", "secondary: Kumar and Mir (2012), via the Devi thesis"),
    56: ("Ambri", "has_trait_value", "TSS 16.35%, total sugars 12.11%, acidity 0.07% (least)", G.C, "Kashmir", "secondary, via the Devi thesis"),
    2: ("Ambri", "has_trait_value", "acidity 0.12%, minimum (Braeburn 0.33%, Granny Smith 0.31%)", G.B, "Kashmir", "1-s2.0-S0254629921002..."),
    139: ("Golden Delicious", "has_trait_value", "CITH Lodh Apple-1 fruit weight 142.64 g highest; Mayan highest TSS 11.13 oB", G.C, "India (Mukteshwar)", "ICAR-CITH Annual Report 2024"),
    140: ("Golden Delicious", "has_trait_value", "fruit weight 123.06 g at 0.75 x 1.5 m (CITH Lodh Apple-1 166.69 g at 2.0 x 1.5 m)", G.C, "India (Mukteshwar)", "ICAR-CITH density trial"),
    152: ("Red Delicious", "has_trait_value", "fruit yield 12.5 kg under vertical axis, second to CITH Lodh Apple-1", G.C, "India (Mukteshwar)", "ICAR-CITH Annual Report 2024"),
    149: ("Ambri", "has_trait_value", "S-alleles S9 S20 (Prima S2 S10, Golden Delicious S2 S3)", G.C, "Kashmir",
          "Self-incompatibility alleles. Directly relevant to pollinizer choice, which is one of the things a grower must get right at purchase and rarely gets told."),

    # ---- site, factor and framework claims -----------------------------
    54: ("Karewa", "performs_well_in", "highest apple yield of the four physiographic units (then foothills, valley floor, side valleys)", G.B, "Kashmir",
         "Yield measured BY physiography -- the empirical counterpart to the AHP studies' modelled claim."),
    201: ("Karewa", "suitability_of", "most favourable zone; soil texture, physiography and elevation the key determinants", G.C, "Kashmir",
          "Fayaz et al. 2025, AHP-GIS model output."),
    203: ("slope", "depends_on", "slope and elevation limit the extent of suitable apple land", G.C, "Kashmir", "Fayaz et al. 2025"),
    162: ("altitude", "depends_on", "seven AHP factors: LULC, elevation, slope, aspect, temperature, rainfall, soil texture", G.C, "Kashmir",
          "Maheen & Romshoo 2025. NOTE: s41324-025-00611-6Fayaz...pdf is byte-identical to this file, so indices 204-206 are the same sentences and were rejected as duplicates."),
    18: ("slope", "depends_on", "slope, altitude and aspect determine crop requirement availability, acting as agronomic limitations", G.C, "Kashmir", "Lone et al. 2023"),
    67: ("chilling requirement", "depends_on", "suitability = not limited by excessive cold or summer heat, no spring frost risk, adequate chill portions, GDD requirement met", G.C, "global",
         "Meza et al. five-index framework. This is the definition the chill layer should implement once the SKUAST-K daily series arrives."),
    160: ("chilling requirement", "requires", "800-1200 chilling hours depending on variety, for high-density apple", G.D, "India",
          "Industry/extension document, no primary source. Better than the unattributed 'general pomology literature' edge in the seed set, but still grade D -- shown, not scored."),
    70: ("yield", "depends_on", "zinc fertilization did NOT influence tree vigour, fruit set, yield, fruit weight, firmness, colour, russeting, SSC or acidity", G.B, "not stated",
         "A negative result, and a commercially useful one -- micronutrient sprays are widely sold."),
    4: ("Kashmir apple sector", "gap", "no suitable pollinizer varieties, spring frost damage, disease susceptibility, no late-blooming varieties", G.C, "Kashmir",
        "Constraint statement. NOTE: extracted from 2016_screeningofrootstocks_srivastava.pdf, which is actually Wani et al. (2020) -- the filename lies."),
    158: ("altitude", "performs_well_in", "early-maturing cultivars with rapid colour development suited to low-to-mid altitude", G.D, "Kashmir",
          "Trade/news piece, no primary source. Display only."),
}

# idx -> rejection category
REJECT_CATEGORY: dict[int, str] = {}


def _rej(category: str, *idxs: int) -> None:
    for i in idxs:
        REJECT_CATEGORY[i] = category


_rej("duplicate sentence (same paper filed twice, or repeated in summary)",
     19, 40, 41, 42, 43, 95, 96, 98, 103, 105, 106, 107, 108, 110, 129, 177,
     178, 179, 180, 197, 204, 205, 206, 214, 154, 174)
_rej("methods, background or aim -- no claim asserted",
     3, 6, 20, 57, 61, 62, 63, 64, 65, 66, 68, 69, 73, 78, 112, 113, 119, 122,
     131, 137, 138, 143, 144, 147, 156, 165, 172, 181, 182, 185, 186, 189, 190,
     192, 194, 195, 198, 199, 200, 207, 208, 216)
_rej("entity pairing wrong (crosses clauses, or 'Lal Ambri' matched as 'Ambri')",
     1, 11, 12, 25, 27, 31, 35, 58, 59, 80, 82, 83, 84, 85, 86, 88, 89, 90, 92,
     93, 97, 99, 100, 101, 102, 104, 109, 111, 123, 132, 133, 134, 148, 153,
     159, 163, 164, 187, 188, 191, 196, 202, 212, 215)
_rej("subject rootstock or cultivar not named in the sentence",
     5, 114, 121, 167, 169, 170)
_rej("not apple (pear, plum, peach, chilli, saffron, citrus)",
     10, 60, 130, 135, 141, 142, 150)
_rej("hedged or speculative", 210)
_rej("figure caption or table dump without a stated result")


def main() -> int:
    path = ROOT / "data" / "candidates.csv"
    rows = list(csv.DictReader(path.open(encoding="utf-8")))

    targets = [i for i, r in enumerate(rows) if r["status"] == "unreviewed"]
    decided = set(ACCEPT) | set(REJECT_CATEGORY)
    undecided = [i for i in targets if i not in decided]
    stray = decided - set(targets)

    if stray:
        print(f"ERROR: {len(stray)} decisions point at already-reviewed rows: "
              f"{sorted(stray)[:10]}")
        return 1
    if undecided:
        print(f"ERROR: {len(undecided)} candidates have no decision: {undecided}")
        return 1

    out = []
    for i in targets:
        r = rows[i]
        if i in ACCEPT:
            subj, rel, obj, grade, region, note = ACCEPT[i]
            r["status"] = "accepted"
            r["reviewer_note"] = note
            out.append({
                "subject": subj, "relation": rel, "object": obj,
                "value": r["numbers"], "citation": r["source_file"],
                "grade": grade.value, "source_held": "True",
                "note": f"[{region}] {note}", "correction": "",
                "original_relation": r["relation"],
                "evidence_page": r["page"],
                "evidence_sentence": " ".join(r["sentence"].split())[:400],
            })
        else:
            r["status"] = "rejected"
            r["reviewer_note"] = REJECT_CATEGORY[i]

    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    # append to the extracted-edge file produced by 05
    edges_path = ROOT / "data" / "edges_extracted.csv"
    existing = list(csv.DictReader(edges_path.open(encoding="utf-8")))
    with edges_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(existing[0].keys()))
        w.writeheader()
        w.writerows(existing)
        w.writerows(out)

    print(f"reviewed {len(targets)} candidates")
    print(f"  accepted {len(out)}  rejected {len(targets) - len(out)}  "
          f"({len(out) / len(targets):.0%} acceptance)")
    print("  grades:", dict(sorted(Counter(r['grade'] for r in out).items())))
    print("\n  rejection reasons:")
    for cat, n in Counter(REJECT_CATEGORY[i] for i in targets
                          if i in REJECT_CATEGORY).most_common():
        print(f"    {n:4}  {cat}")
    print(f"\n  edges_extracted.csv now holds {len(existing) + len(out)} edges")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
