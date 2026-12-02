"""Check the BrAPI files: every value sourced, nothing lost, nothing altered."""
import json
import pathlib

ROOT = pathlib.Path(r"C:\Users\DELL\OneDrive - IIT Delhi\PHD CSE\3rd sem\ICTD"
                    r"\varta\data\catalogue")
OUT = ROOT / "brapi"

germ = json.loads((OUT / "germplasm.json").read_text(encoding="utf-8"))["result"]["data"]
attrs = json.loads((OUT / "germplasmattributes.json").read_text(encoding="utf-8"))["result"]["data"]
vals = json.loads((OUT / "germplasmattributevalues.json").read_text(encoding="utf-8"))["result"]["data"]

problems = []

# 1. every value row carries a real source
for v in vals:
    p = v.get("additionalInfo", {}).get("provenance")
    if not p or not p.get("sourceFile") or not p.get("verbatimText"):
        problems.append("value with no source: %s / %s"
                        % (v["germplasmDbId"], v["attributeName"]))
    if p and p.get("documentId") == "UNKNOWN":
        problems.append("unmapped document: %s" % p["sourceFile"])

# 2. every value points at a defined attribute
known = {a["attributeDbId"] for a in attrs}
for v in vals:
    if v["attributeDbId"] not in known:
        problems.append("undefined attribute: " + v["attributeDbId"])

# 3. every value points at a real germplasm
gids = {g["germplasmDbId"] for g in germ}
for v in vals:
    if v["germplasmDbId"] not in gids:
        problems.append("orphan value: " + v["germplasmDbId"])

# 4. nothing lost: rebuild the (record, field, value) set from the originals
#    and check each one appears, with the same value
PASSPORT = {"origin", "parentage"}
ALIAS = {"season": "time_for_harvest_ripening",
         "flowering_group": "time_of_beginning_of_flowering",
         "fruit.size": "fruit_size", "fruit.colour": "fruit_overcolor_hue",
         "fruit.tree_habit": "tree_habit", "fruit.taste": "fruit_taste",
         "fruit.firmness": "fruit_firmness",
         "picking_time": "harvest_picking_window",
         "cold_storage_months": "cold_storage_capacity_months",
         "chill_requirement_hours": "winter_chilling_requirement_hours",
         "pollinizers": "compatible_pollinizers",
         "conservation_status": "conservation_status",
         "performance.mean_yield_kg_per_tree": "mean_yield_kg_per_tree",
         "performance.mean_fancy_grade_kg_per_tree": "mean_fancy_grade_kg_per_tree",
         "series": "rootstock_series", "vigour_class": "tree_vigor",
         "tree_size_pct_of_standard": "tree_size_pct_of_standard",
         "recommended_for": "recommended_for",
         "reaction.scab": "reaction_apple_scab",
         "reaction.alternaria_blotch": "reaction_alternaria_leaf_blotch",
         "reaction.marssonina_blotch": "reaction_marssonina_blotch",
         "reaction.powdery_mildew": "reaction_powdery_mildew",
         "reaction.collar_rot": "reaction_collar_rot",
         "reaction.crown_gall": "reaction_crown_gall",
         "reaction.crown_rot": "reaction_crown_rot",
         "reaction.fire_blight": "reaction_fire_blight",
         "reaction.white_root_rot": "reaction_white_root_rot",
         "reaction.woolly_aphid": "reaction_woolly_aphid"}


def getp(o, path):
    for k in path.split("."):
        if not isinstance(o, dict) or k not in o:
            return None
        o = o[k]
    return o


legacy = {g["additionalInfo"]["legacyId"]: g["germplasmDbId"] for g in germ}
have = {}
for v in vals:
    have.setdefault((v["germplasmDbId"], v["attributeName"]), []).append(v["value"])

expected = 0
for fname in ("cultivars.json", "rootstocks.json"):
    for r in json.loads((ROOT / fname).read_text(encoding="utf-8"))["records"]:
        gid = legacy[r["id"]]
        for e in r["evidence"]:
            for f in e["fields"]:
                if f in PASSPORT:
                    continue
                name = (f[7:] if f.startswith("traits.")
                        else f[13:] if f.startswith("quantitative.")
                        else ALIAS.get(f, f))
                val = getp(r, f)
                if val is None:
                    continue
                expected += 1
                got = have.get((gid, name))
                if got is None:
                    problems.append("LOST %s %s" % (r["id"], f))
                elif val not in got:
                    problems.append("CHANGED %s %s: %r not in %r"
                                    % (r["id"], f, val, got))

# 5. passport values survived on the Germplasm object
ISO3 = {"New Zealand": "NZL", "USA": "USA", "Australia": "AUS", "Italy": "ITA",
        "Netherlands": "NLD", "SKUAST-K bred": "IND",
        "bred in Jammu and Kashmir": "IND",
        "indigenous to the Kashmir Himalaya": "IND"}
for fname in ("cultivars.json", "rootstocks.json"):
    for r in json.loads((ROOT / fname).read_text(encoding="utf-8"))["records"]:
        g = next(x for x in germ if x["germplasmDbId"] == legacy[r["id"]])
        if r.get("origin") and g["countryOfOriginCode"] != ISO3.get(r["origin"]):
            problems.append("origin lost: " + r["id"])
        if g["additionalInfo"].get("countryOfOriginVerbatim") != r.get("origin"):
            problems.append("origin verbatim lost: " + r["id"])
        if (r.get("parentage") or None) != (g["pedigree"] or None):
            problems.append("pedigree lost: " + r["id"])

print("Germplasm               :", len(germ))
print("GermplasmAttribute      :", len(attrs))
print("GermplasmAttributeValue :", len(vals), "(expected %d)" % expected)
print("attributePUI filled     :", sum(1 for a in attrs if a["attributePUI"]),
      "of", len(attrs))
print("problems                :", len(problems))
for p in problems[:20]:
    print("   ", p)
print("\nRESULT:", "clean" if not problems else "PROBLEMS")
