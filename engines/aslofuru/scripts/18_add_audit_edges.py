"""Edges recovered from the 18 papers the corpus audit found unread.

Each was read in full before entry. Same rules as every other edge: a grade,
a region, the page it came from, and the sentence it rests on.

Two of these papers are the reason the audit mattered. Marini et al. (2006) is
a second multi-site multi-year NC-140 trial and therefore a second grade-A
source. Chauhan et al. (2026) is a real Indian-Himalayan rootstock trial that
the extractor had already quoted from without anyone reading the paper.

Note carefully: **Chauhan is Solan, Himachal Pradesh, not Kashmir** (1,279 m,
sub-temperate). It is transferred evidence, and it is recorded as such.
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OUT = ROOT / "data" / "edges_audit.csv"

# subject, relation, object, grade, region, citation, page, sentence, note
EDGES = [
    # ---- Marini et al. (2006), NC-140, 20 locations, 10 seasons -----------
    ("M.26", "susceptible_to", "fire blight -- the main cause of tree loss",
     "A", "North America (20 sites)", "2006NC1401994semidwarfGalaJAmPS.pdf", 3,
     "For M.26, tree losses were due primarily to fire blight.",
     "NC-140 1994 semi-dwarf trial, 20-21 locations, 10 growing seasons, "
     "randomized complete block. Multi-site AND multi-year, so grade A."),

    ("M.26", "has_trait_value",
     "smallest tree spread of the four semi-dwarf rootstocks; TCSA the most "
     "variable across sites", "A", "North America (20 sites)",
     "2006NC1401994semidwarfGalaJAmPS.pdf", 1,
     "TCSA was most variable for M.26; at some sites, trees on G.30 had larger "
     "trunks than trees on M.26.",
     "THE POINT OF A MULTI-SITE TRIAL: M.26 does not rank consistently. Its "
     "size depends on the site, which is precisely the interaction a "
     "single-site trial cannot see and a recommendation must respect."),

    ("M.26", "has_trait_value",
     "cumulative yield efficiency higher than G.30", "A",
     "North America (20 sites)", "2006NC1401994semidwarfGalaJAmPS.pdf", 1,
     "Although the effect of rootstock was not consistent, cumulative yield "
     "efficiency tended to be lower for G.30 than for M.26 or V.2.",
     "Reported with its own caveat -- the authors say the effect was not "
     "consistent across sites."),

    ("MM.106", "susceptible_to",
     "collar rot and brown line necrosis, causing high tree mortality that "
     "limits its use", "C", "North America",
     "2006NC1401994semidwarfGalaJAmPS.pdf", 1,
     "MM.106 is the most dwarfing and most productive of the semi-dwarf "
     "rootstocks, but its use is limited due to high tree mortality "
     "associated with collar rot and brown line necrosis.",
     "Background statement citing earlier work, not a result of this trial, "
     "so grade C. It independently corroborates the Swat root-rot caveat "
     "(Rabi et al. 2014) from a completely different continent."),

    ("M.7", "susceptible_to",
     "abundant root suckering; trees may lean with some cultivars", "C",
     "North America", "2006NC1401994semidwarfGalaJAmPS.pdf", 1,
     "M.7 produces an abundance of root suckers and when budded to certain "
     "cultivars, trees may lean.",
     "Background statement citing earlier work. First evidence of any kind "
     "about M.7 in this graph."),

    # ---- Chauhan et al. (2026), BMC Plant Biology, Solan, HP --------------
    ("MM.111", "performs_well_in",
     "vegetative growth, yield and physiological efficiency (as EMLA 111)",
     "B", "Himachal Pradesh",
     "Chauhan2026_rootstock-modulation-scion-NW-Himalaya_BMCPlantBiol.pdf", 1,
     "Among the rootstocks, EMLA 111 consistently supported better vegetative "
     "growth, yield performance and physiological efficiency.",
     "FIRST EVIDENCE OF ANY KIND ABOUT MM.111 IN THIS GRAPH -- it previously "
     "returned 'no evidence'. Solan, Himachal Pradesh at 1,279 m, "
     "sub-temperate; two seasons on three-year-old trees. Not Kashmir."),

    ("Red Velox", "performs_well_in",
     "yield efficiency relative to tree size, on EMLA 111 -- semi-vigorous, "
     "upright habit suited to close spacing", "B", "Himachal Pradesh",
     "Chauhan2026_rootstock-modulation-scion-NW-Himalaya_BMCPlantBiol.pdf", 13,
     "In contrast, other scion-rootstock combinations, particularly those "
     "exhibiting semi-vigorous growth and more upright habits (such as "
     "'Jeromine' and 'Red Velox' on EMLA 111), demonstrated higher yield "
     "efficiency relative to their vegetative size.",
     "Read with the conclusion below: the most vigorous combination is NOT "
     "the one recommended for high density."),

    ("M.9", "has_trait_value",
     "highest fruit set of the combinations tested (as EMLA 9, with Gala "
     "Schniga Schnico)", "B", "Himachal Pradesh",
     "Chauhan2026_rootstock-modulation-scion-NW-Himalaya_BMCPlantBiol.pdf", 1,
     "Highest spur density was observed in Schlect Spur/EMLA 111, whereas the "
     "highest fruit set was exhibited in Gala Schniga Schnico/EMLA 9.",
     "EMLA 9 is a virus-free clone of M.9."),

    ("MM.111", "has_trait_value",
     "moderate-vigour combinations preferred over MM.111's highest-vigour "
     "pairing for high-density orchards", "B", "Himachal Pradesh",
     "Chauhan2026_rootstock-modulation-scion-NW-Himalaya_BMCPlantBiol.pdf", 13,
     "For high-density planting objectives focused on maximizing orchard "
     "productivity per unit area with manageable tree size and optimized "
     "light interception, semi-vigorous scion-rootstock combinations with "
     "upright growth habits may be preferable over the highly vigorous 'Gala "
     "Schniga Schnico' on EMLA 111.",
     "The authors' own qualification of their headline result. Vigour and "
     "suitability for high density are not the same thing."),

    # ---- Sahu et al., PLOS ONE -------------------------------------------
    ("chilling requirement", "requires",
     "1,000-1,500 chilling hours for apple, chilling hours being hours below "
     "7 degrees C", "C", "Himachal Pradesh", "file.pdf", 2,
     "a mean temperature of 21 to 24 C during growth period of six months "
     "from March-August (MAMJJA), total annual rainfall of 100-125 cm, and "
     "1000-1500 chilling hours.",
     "A SOURCED replacement for the graph's unattributed 'general pomology "
     "literature' chill range, which scores zero. Sahu et al. cite their own "
     "refs [3,4] for it, so read those before relying on it."),

    ("apple orchards", "depends_on",
     "chilling hours, annual rainfall and growing-season temperature -- the "
     "stated causes of the upward shift in Himalayan orchards", "C",
     "Himachal Pradesh", "file.pdf", 1,
     "Data catalogued from different time periods indicates that the "
     "northward shift (towards higher altitude) is due to changes in chilling "
     "hours, total annual rainfall and mean surface temperature during the "
     "apple growing season.",
     "This paper also COMPUTES CHILLING HOURS PER DISTRICT. Not a substitute "
     "for the daily SKUAST-K series -- it cannot resolve within-valley "
     "variation by elevation -- but chill was previously recorded as wholly "
     "unavailable, and that was wrong."),


    # ---- Sahu et al., continued: the district-level chill results ---------
    ("chilling requirement", "depends_on",
     "altitude -- chill is at or above optimum in high and mid-altitude "
     "districts and below threshold in low-altitude ones (Himachal Pradesh)",
     "C", "Himachal Pradesh", "file.pdf", 7,
     "Our calculations show that the number of chilling hours is optimum in "
     "the high and mid altitudinal districts compared to low altitudinal ones.",
     "Chill computed 1975-2014 from Tmax/Tmin with day length and latitude "
     "(their eqs 1-3), trends tested with Mann-Kendall and Sen's slope. The "
     "method still needs DAILY temperature, so it does not remove the "
     "SKUAST-K dependency -- but it is a worked protocol we can copy."),

    ("chilling requirement", "gap",
     "declining chill has already reduced apple area and production in the "
     "low-altitude districts (Sirmaur, Solan), while excess chill is easing "
     "in the highest (Chamba, Lahaul & Spiti), possibly opening new land",
     "C", "Himachal Pradesh", "file.pdf", 7,
     "a low but continuous rate of decrease in low altitudinal districts "
     "especially in Sirmaur and Solan has directly affected the area and "
     "production of apple due to the low number of chilling hours.",
     "The mechanism runs in BOTH directions: too little chill at the bottom, "
     "too much at the top. Kashmir suitability models treat high elevation as "
     "unsuitable via frost alone and do not represent excess chill at all."),

    ("apple orchards", "depends_on",
     "reduced snow depth, named by 90% of surveyed growers as the reason "
     "orchards are moving uphill", "C", "Himachal Pradesh", "file.pdf", 16,
     "90% of respondents said a decrease in snow depth that influenced the "
     "chilling hours during winter is the main reason behind this shift in "
     "apple orchards.",
     "A FOURTH grower survey in the corpus, missed alongside the other three. "
     "Sample size and instrument are not stated in the text we extracted, so "
     "treat the 90% as indicative. Growers named a mechanism -- snow depth -- "
     "that appears in none of the suitability models we have examined."),

    # ---- Dhami et al. (2012), Uttarakhand --------------------------------
    ("chilling requirement", "suitability_of",
     "weighted highest of all factors in a Himalayan suitability model: "
     "chilling hours 35%, temperature 30%, PDI 15%, soil depth 10%, pH 10%",
     "C", "Uttarakhand", "Jaya_J.Agrometeorol.SpIssue.Vol-14-20121.pdf", 1,
     "Chilling Hours 35 2 Average Temperature 30 3 Soil Depth 10 4 PDI 15 5 "
     "pH 10.",
     "A THIRD published weight vector for Himalayan apple suitability, and "
     "the only one that includes chill at all. Both Kashmir studies omit "
     "chill entirely, and this one makes it the largest single weight. Cited "
     "as reference [4] of our own proposal."),

    ("altitude", "suitability_of",
     "upper hilly region unsuitable for apple and pear owing to skeletal "
     "soils and chilling injury", "C", "Uttarakhand",
     "Jaya_J.Agrometeorol.SpIssue.Vol-14-20121.pdf", 1,
     "Result showed that the upper hilly region is unsuitable for Apple and "
     "Pear due to presence of skeletal soils and chilling injuries.",
     "Note the mechanism: too much cold, not too little. Both Kashmir models "
     "treat high elevation as unsuitable via frost; this names soil depth as "
     "the co-cause."),

    # ---- Dar, Wani & Dhar (2015), Kashmir germplasm ----------------------
    ("Ambri", "has_trait_value",
     "characterised across 38 morphological traits with Lal Ambri, Raj Ambri, "
     "Ambri Cross, American Trel, Delicious and Gole Delicious; all diploid "
     "2n=34", "B", "Kashmir", "10_39.pdf", 1,
     "Delicious, Gole Delicious, Lal Ambri, Raj Ambri, American Trel and "
     "Ambri Cross were studied using 38 morphological characters with main "
     "emphasis on fruit and leaf morphology.",
     "Confirms that Ambri, Lal Ambri, Raj Ambri and Ambri Cross are DISTINCT "
     "cultivars. Our extractor previously conflated 'Lal Ambri' with 'Ambri' "
     "and those candidates were rejected in review for exactly this reason."),

    ("American Trel", "performs_well_in",
     "the Indian fruit market, with Lal Ambri and Delicious; the other "
     "Kashmir cultivars studied have not attained commercial status", "C",
     "Kashmir", "10_39.pdf", 1,
     "Delicious, Lal Ambri and American Trel are highly acceptable in the "
     "Indian fruit market compared to other cultivars which have not attained "
     "commercial status as yet.",
     "Market acceptance, not agronomic performance. Relevant because a "
     "cultivar that grows well but cannot be sold is not a recommendation."),
]

FIELDS = ["subject", "relation", "object", "value", "citation", "grade",
          "source_held", "note", "correction", "region", "original_relation",
          "evidence_page", "evidence_sentence"]


def main() -> int:
    rows = []
    for subj, rel, obj, grade, region, cite, page, sent, note in EDGES:
        rows.append({
            "subject": subj, "relation": rel, "object": obj, "value": "",
            "citation": cite, "grade": grade, "source_held": "True",
            "note": f"[{region}] {note}", "correction": "", "region": region,
            "original_relation": rel, "evidence_page": page,
            "evidence_sentence": sent,
        })
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    print(f"wrote {len(rows)} recovered edges -> {OUT.name}")
    print("  grades :", dict(sorted(Counter(r["grade"] for r in rows).items())))
    print("  regions:", dict(Counter(r["region"] for r in rows).most_common()))
    print("  sources:", len({r["citation"] for r in rows}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
