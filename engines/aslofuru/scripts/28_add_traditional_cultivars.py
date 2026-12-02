"""Add the traditional Kashmir apple varieties to the cultivar catalogue.

The catalogue was built from the POP, which is the High Density Apple package
and therefore describes only modern commercial varieties. That left a hole in
a tool meant for Kashmir: Ambri is the valley's heritage variety and it was
not in the file at all, nor was Maharaji, the one indigenous variety with
recorded scab resistance.

Every field below is a quote from a PDF we hold, with the page. Where the
sources do not state something it stays null -- notably chill requirement,
which nobody has published for any of these either. Season for American Trel
is left null on purpose: Wani's late-season list reads "American, Ambri,
Sunhari, Kitheheme Trel", and reading the bare "American" as "American Trel"
is an inference, not a citation.

Run:  py -3.11 scripts/28_add_traditional_cultivars.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CAT = ROOT / "data" / "catalogue" / "cultivars.json"

WANI = "project papers/2016_screeningofrootstocks_srivastava.pdf"
RASOOL = "project papers/s10341-023-00974-w.pdf"
MORPH = "project papers/google scholar papers/10_39.pdf"
KHAJURIA = ("project papers/"
            "screening-of-apple-germplasm-of-kashmir-himalayas-for-scab-"
            "a1cqkkso3h.pdf")
DAR = ("project papers/Distributionofapplescabraceflorandidentification"
       "resistantsources.pdf")
DAR = ("project papers/Distributionofapplescabracefloraandidentificationof"
       "resistantsourcesagainstventuriainaequalisinKashmir.pdf")

#: The Wani file name says Srivastava 2016; the contents are a different
#: paper. The note travels with every claim taken from it so the mismatch is
#: never silently inherited.
WANI_NOTE = ("FILENAME IS WRONG: the file is named 2016_screeningofrootstocks"
             "_srivastava.pdf but its contents are Wani et al. (2020). Cite "
             "the contents, not the name.")


def ev(fields, src, page, region, grade, quote, note=""):
    return {"fields": fields, "source_file": src, "page": page,
            "region": region, "grade": grade, "source_held": True,
            "quote": quote, "note": note}


RECORDS = [
    {
        "id": "Ambri",
        "preferred_name": "Ambri",
        "aliases": ["Kashmir Ambri", "Kashmiri Ambri"],
        "season": "late",
        "origin": "indigenous to the Kashmir Himalaya",
        "fruit": {},
        "flowering_group": None,
        "pollinizers": [],
        "picking_time": None,
        "cold_storage_months": None,
        "chill_requirement_hours": None,
        "conservation_status": "at the verge of extinction",
        "reaction": {"scab": "susceptible"},
        "note": "The heritage variety of the valley. Every source that "
                "mentions it agrees on two things: it is indigenous, and it "
                "is being displaced by the Delicious group.",
        "evidence": [
            ev(["origin"], RASOOL, 10, "Kashmir", "B",
               "Among these, ‘Kashmir Ambri’ and ‘Maharaji’ "
               "are indigenous genotypes of the Kashmir Himalayan region."),
            ev(["season"], WANI, 5, "Kashmir", "C",
               "Late season—American, Ambri, Sunhari, Kitheheme Trel, "
               "Chamura, Golden Delicious, Firdous, Lal Ambri, Top Red, Red "
               "Gold, and Fuji.", WANI_NOTE),
            ev(["conservation_status"], WANI, 1, "Kashmir", "C",
               "Due to the monoculture of Delicious group, many indigenous "
               "cultivars, including Ambri, Kashur Farash, and Shireen Dahan, "
               "are at the verge of extinction.", WANI_NOTE),
            ev(["reaction.scab"], DAR, 3, "Kashmir", "B",
               "Ambri, Cox Orange Pippen, Gala, Gulshan, Lal Ambri, Red "
               "Delicious, Red Gold and Spartan were susceptible to all the 4 "
               "races of pathogen (Table 2)."),
            ev(["reaction.scab"], KHAJURIA, 4, "Kashmir", "B",
               "[Lane 1, Ambri (S); lane 2, Red Delicious (S); lane 3, "
               "Chemura (S); lane 4, YP 105 (S); lane 5, Golden Delicious "
               "(M); lane 6, Khuroo (R); lane 7, Firdous (R); lane 8, "
               "Maharaji (R); lane 9, Shireen (R)",
               "Second, independent confirmation of susceptibility, by "
               "marker screening rather than race inoculation."),
        ],
    },
    {
        "id": "Maharaji",
        "preferred_name": "Maharaji",
        "aliases": [],
        "season": None,
        "origin": "indigenous to the Kashmir Himalaya",
        "fruit": {},
        "flowering_group": None,
        "pollinizers": [],
        "picking_time": None,
        "cold_storage_months": None,
        "chill_requirement_hours": None,
        "reaction": {"scab": "resistant"},
        "note": "The one indigenous Kashmir variety with recorded scab "
                "resistance, and the sources suggest the resistance gene is "
                "not one of the known ones. That makes it the most "
                "interesting variety in this file for breeding, and it is "
                "not in the official high-density package at all.",
        "evidence": [
            ev(["origin"], RASOOL, 10, "Kashmir", "B",
               "Among these, ‘Kashmir Ambri’ and ‘Maharaji’ "
               "are indigenous genotypes of the Kashmir Himalayan region."),
            ev(["reaction.scab"], KHAJURIA, 7, "Kashmir", "B",
               "Maharaji is another well known scab resistant cultivar in "
               "Kashmir valley. ... So, it seems that Maharaji contains new "
               "scab resistance gene(s) other than those already known."),
        ],
    },
    {
        "id": "Lal.Ambri",
        "preferred_name": "Lal Ambri",
        "aliases": [],
        "season": "late",
        "origin": "bred in Jammu and Kashmir",
        "parentage": "Red Delicious x Ambri",
        "fruit": {},
        "flowering_group": None,
        "pollinizers": [],
        "picking_time": None,
        "cold_storage_months": None,
        "chill_requirement_hours": None,
        "reaction": {"scab": "susceptible"},
        "note": "A cross of the heritage variety with the commercial one. It "
                "inherited Ambri's scab susceptibility.",
        "evidence": [
            ev(["parentage", "origin"], WANI, 6, "Kashmir", "C",
               "Hybridization program in the State resulted in the release of "
               "Lal Ambri (Red Delicious x Ambri) and Sunhari (Ambri x Golden "
               "Delicious).", WANI_NOTE),
            ev(["season"], WANI, 5, "Kashmir", "C",
               "Late season—American, Ambri, Sunhari, Kitheheme Trel, "
               "Chamura, Golden Delicious, Firdous, Lal Ambri, Top Red, Red "
               "Gold, and Fuji.", WANI_NOTE),
            ev(["reaction.scab"], DAR, 3, "Kashmir", "B",
               "Ambri, Cox Orange Pippen, Gala, Gulshan, Lal Ambri, Red "
               "Delicious, Red Gold and Spartan were susceptible to all the 4 "
               "races of pathogen (Table 2)."),
        ],
    },
    {
        "id": "Sunhari",
        "preferred_name": "Sunhari",
        "aliases": ["Sunehri"],
        "season": "late",
        "origin": "bred in Jammu and Kashmir",
        "parentage": "Ambri x Golden Delicious",
        "fruit": {},
        "flowering_group": None,
        "pollinizers": [],
        "picking_time": None,
        "cold_storage_months": None,
        "chill_requirement_hours": None,
        "reaction": {},
        "evidence": [
            ev(["parentage", "origin"], WANI, 6, "Kashmir", "C",
               "Hybridization program in the State resulted in the release of "
               "Lal Ambri (Red Delicious x Ambri) and Sunhari (Ambri x Golden "
               "Delicious).", WANI_NOTE),
            ev(["season"], WANI, 5, "Kashmir", "C",
               "Late season—American, Ambri, Sunhari, Kitheheme Trel, "
               "Chamura, Golden Delicious, Firdous, Lal Ambri, Top Red, Red "
               "Gold, and Fuji.", WANI_NOTE),
        ],
    },
    {
        "id": "Razakwari",
        "preferred_name": "Razakwari",
        "aliases": [],
        "season": "mid-season",
        "origin": None,
        "fruit": {},
        "flowering_group": None,
        "pollinizers": [],
        "picking_time": None,
        "cold_storage_months": None,
        "chill_requirement_hours": None,
        "reaction": {},
        "note": "Named among the valley's prominent cultivars, but nothing "
                "beyond season and that standing is recorded anywhere we "
                "hold.",
        "evidence": [
            ev(["season"], WANI, 5, "Kashmir", "C",
               "Mid-season—Razakwari, Jonathan, Cox’s Orange Pippin, "
               "Red Gold, Rome Beauty, Scarlet Spur, Royal Delicious, "
               "Rich-e-Red, Red Delicious, Starkrimson, Red Chief, Oregon "
               "Spur, Gala, Granny Smith, Gala Must, Vance Delicious, Silver "
               "Spur, and Golden Spur.", WANI_NOTE),
        ],
    },
    {
        "id": "Hazratbali",
        "preferred_name": "Hazratbali",
        "aliases": [],
        "season": "early",
        "origin": None,
        "fruit": {},
        "flowering_group": None,
        "pollinizers": [],
        "picking_time": None,
        "cold_storage_months": None,
        "chill_requirement_hours": None,
        "reaction": {},
        "evidence": [
            ev(["season"], WANI, 5, "Kashmir", "C",
               "Early season—Hazratbali, Saharanpuri, Benoni, Michal, "
               "Mollies Delicious, and Tydeman’s Early.", WANI_NOTE),
        ],
    },
    {
        "id": "American.Trel",
        "preferred_name": "American Trel",
        "aliases": ["American Trael"],
        "season": None,
        "origin": None,
        "fruit": {"firmness": "highest of the six genotypes compared",
                  "tree_habit": "spreading"},
        "flowering_group": None,
        "pollinizers": [],
        "picking_time": None,
        "cold_storage_months": None,
        "chill_requirement_hours": None,
        "reaction": {},
        "note": "Season deliberately left unrecorded. Wani's late-season list "
                "reads \"American, Ambri, Sunhari, Kitheheme Trel\" and "
                "reading the bare \"American\" as this variety is an "
                "inference, not a citation.",
        "evidence": [
            ev(["fruit.firmness"], MORPH, 5, "Kashmir", "B",
               "In the present investigation maximum firmness of fruit was "
               "found in ‚American Trel‘"),
            ev(["fruit.tree_habit"], MORPH, 2, "Kashmir", "B",
               "The most common tree habit was upright but spreading type "
               "was found in ‚Gole Delicious‘ and ‚American "
               "Trel‘."),
        ],
    },
]


def main() -> int:
    data = json.loads(CAT.read_text(encoding="utf-8"))
    have = {r["id"] for r in data["records"]}
    added = [r for r in RECORDS if r["id"] not in have]
    if not added:
        print("all traditional varieties already present")
        return 0
    data["records"].extend(added)
    CAT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(f"added {len(added)} traditional varieties:")
    for r in added:
        n = len(r["evidence"])
        print(f"  {r['preferred_name']:16} {n} evidence entr"
              f"{'y' if n == 1 else 'ies'}")
    print(f"cultivars.json now holds {len(data['records'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
