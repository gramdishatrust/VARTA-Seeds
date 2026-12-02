"""Convert data/catalogue/*.json to BrAPI v2.1 — one standard, three of its
own object types.

    Germplasm                 passport; MCPD is merged into this object in
                              v2.1, so MCPD is not a second format
    GermplasmAttribute        one definition per descriptor
    GermplasmAttributeValue   one row per recorded value, each carrying its
                              own source document, page and quote

Field names below are taken from the v2.1 specification:
    Specification/BrAPI-Germplasm/Germplasm/Schemas/GermplasmNewRequest.yaml
    Specification/BrAPI-Germplasm/Germplasm_Attributes/Schemas/
        GermplasmAttributeNewRequest.yaml
    Specification/BrAPI-Germplasm/Germplasm_Attribute_Values/Schemas/
        GermplasmAttributeValueNewRequest.yaml

Rules: nothing is invented, nothing is dropped, every value carries its source.
"""
import json
import pathlib
import re

ROOT = pathlib.Path(r"C:\Users\DELL\OneDrive - IIT Delhi\PHD CSE\3rd sem\ICTD"
                    r"\varta\data\catalogue")
OUT = ROOT / "brapi"
OUT.mkdir(exist_ok=True)

ISO3 = {"New Zealand": "NZL", "USA": "USA", "Australia": "AUS",
        "Italy": "ITA", "Netherlands": "NLD", "SKUAST-K bred": "IND",
        "bred in Jammu and Kashmir": "IND",
        "indigenous to the Kashmir Himalaya": "IND"}

#: read back from the catalogue, where each code carries its own gd.eppo.int
#: evidence entry
import json as _json
EPPO = {r["id"]: r["eppo_code"] for r in _json.loads(
    (ROOT / "diseases.json").read_text(encoding="utf-8"))["records"]
    if r.get("eppo_code")}

DOCID = {
    "mentor doc/POP-High-Density-Apple.pdf": "SKUAST_POP_HDP",
    "mentor doc/uthrakhnad specif.pdf": "IJAS_90_1_KUMAR_2020",
    "mentor doc/Evaluation-of-different-apple-planting-systems-in-high-mid-and-low-altitudes-of-Kashmir-Valley.pdf": "TBF_2023_REHMAN",
    "mentor doc/APPLE.pdf": "NHB_APPLE_MODEL",
    "mentor doc/icar.pdf": "INDFARM_2026_KUMAR",
    "mentor doc/9-5-403-591.pdf": "JPP_2020_CHAUHAN",
    "mentor doc/04_Innovation+from+the+Himalayas.pdf": "INDHORT_SHARMA",
    "project papers/2016_screeningofrootstocks_srivastava.pdf": "SPRINGER_WANI_2020",
    "project papers/Maheen, M. & Romshoo, S.A. (2025.pdf": "SIR_2025_MAHEEN",
    "project papers/Bhat2822018CJAST41932.pdf": "CJAST_2018_BHAT",
    "project papers/s10341-023-00974-w.pdf": "ERWOBST_2023_NAJAR",
    "project papers/DistributionofapplescabracefloraandidentificationofresistantsourcesagainstventuriainaequalisinKashmir.pdf": "PPJ_2015_DAR",
    "project papers/screening-of-apple-germplasm-of-kashmir-himalayas-for-scab-a1cqkkso3h.pdf": "IJBT_2014_KHAJURIA",
    "project papers/google scholar papers/10_39.pdf": "CHROMBOT_2015_DAR",
    "project papers/jk government schemes doc/ANNUAL REPORT 2024_7cab69fa8840403ebd2c02edffd441fc.pdf": "ICAR_CITH_AR2024",
}

#: descriptor definitions. (attributeName, category, description)
#: attributePUI stays null for the UPOV characters until the character
#: numbers are read off the actual TG/14 and TG/163 documents. We do not
#: hold those documents, so asserting a number would be inventing one.
ATTR = {}


def define(name, category, description, pui=None):
    ATTR[name] = {
        "attributeName": name,
        "attributeCategory": category,
        "attributePUI": pui,
        "attributeDescription": description,
    }
    return name


UPOV14 = "UPOV TG/14/9 (apple fruit varieties). Character number not yet read off the guideline."
UPOV163 = "UPOV TG/163 (apple rootstocks). Character number not yet read off the guideline."
CO = "Crop Ontology CO_333 candidate; term not yet matched."

define("time_of_beginning_of_flowering", "Phenological", UPOV14)
define("time_for_harvest_ripening", "Phenological", UPOV14)
define("tree_habit", "Morphological", UPOV14)
define("fruit_size", "Morphological", UPOV14)
define("fruit_overcolor_hue", "Morphological", UPOV14)
define("tree_vigor", "Morphological", UPOV163)
define("fruit_taste", "Quality", CO)
define("fruit_firmness", "Quality", CO)
define("harvest_picking_window", "Phenological", CO)
define("cold_storage_capacity_months", "Quality", CO)
define("winter_chilling_requirement_hours", "Phenological", CO)
define("compatible_pollinizers", "Reproductive", "Pollinizer cultivars as printed by the source, not resolved against the site.")
define("conservation_status", "Passport", "Conservation status as stated by the source.")
define("mean_yield_kg_per_tree", "Agronomic", CO)
define("mean_fancy_grade_kg_per_tree", "Agronomic", CO)
define("rootstock_series", "Passport", "Clonal rootstock series, e.g. Malling-Merton.")
define("tree_size_pct_of_standard", "Morphological", "Mature tree size as a percentage of a seedling standard.")
define("recommended_for", "Agronomic", "Context the source recommends this rootstock for.")
define("structural_constraints", "Agronomic", "Brittle roots, trellis dependence, snow-load failure. Empty: no source held.")
define("hydrological_constraints", "Agronomic", "Waterlogging and saturated-clay tolerance. Empty: no source held.")

DISEASE_ATTR = {
    # reaction key -> (attribute name, organism, EPPO code)
    # Codes marked (cat) are read back from diseases.json, where each carries
    # its own gd.eppo.int evidence entry. ERWIAM and AGRBTU were verified the
    # same way for organisms the disease catalogue does not hold a record for.
    "scab": ("reaction_apple_scab", "Venturia inaequalis",
             EPPO.get("apple.scab")),
    "alternaria_blotch": ("reaction_alternaria_leaf_blotch",
                          "Alternaria mali",
                          EPPO.get("alternaria.leaf.blotch")),
    "marssonina_blotch": ("reaction_marssonina_blotch",
                          "Diplocarpon coronariae",
                          EPPO.get("marssonina.leaf.blotch")),
    "powdery_mildew": ("reaction_powdery_mildew",
                       "Podosphaera leucotricha", EPPO.get("powdery.mildew")),
    "collar_rot": ("reaction_collar_rot", "Phytophthora cactorum",
                   EPPO.get("collar.rot")),
    "crown_gall": ("reaction_crown_gall", "Agrobacterium tumefaciens",
                   "AGRBTU"),
    "crown_rot": ("reaction_crown_rot", "Phytophthora spp.", None),
    "fire_blight": ("reaction_fire_blight", "Erwinia amylovora",
                    "ERWIAM"),
    "white_root_rot": ("reaction_white_root_rot", "Dematophora necatrix",
                       EPPO.get("white.root.rot")),
    "woolly_aphid": ("reaction_woolly_aphid", "Eriosoma lanigerum",
                     EPPO.get("woolly.apple.aphid")),
}
for _k, (_n, _org, _code) in DISEASE_ATTR.items():
    define(_n, "Biotic stress",
           "Host reaction to %s. EPPO code %s."
           % (_org, _code or "not yet verified"),
           pui=("https://gd.eppo.int/taxon/" + _code) if _code else None)

# old dotted path -> attributeName
PATH = {
    "season": "time_for_harvest_ripening",
    "flowering_group": "time_of_beginning_of_flowering",
    "fruit.size": "fruit_size",
    "fruit.colour": "fruit_overcolor_hue",
    "fruit.tree_habit": "tree_habit",
    "fruit.taste": "fruit_taste",
    "fruit.firmness": "fruit_firmness",
    "picking_time": "harvest_picking_window",
    "cold_storage_months": "cold_storage_capacity_months",
    "chill_requirement_hours": "winter_chilling_requirement_hours",
    "pollinizers": "compatible_pollinizers",
    "conservation_status": "conservation_status",
    "performance.mean_yield_kg_per_tree": "mean_yield_kg_per_tree",
    "performance.mean_fancy_grade_kg_per_tree": "mean_fancy_grade_kg_per_tree",
    "series": "rootstock_series",
    "vigour_class": "tree_vigor",
    "tree_size_pct_of_standard": "tree_size_pct_of_standard",
    "recommended_for": "recommended_for",
}
for _k, (_n, _, _) in DISEASE_ATTR.items():
    PATH["reaction." + _k] = _n

#: passport paths go into the Germplasm object, not into attributes
PASSPORT = {"origin", "parentage"}


def slug(s):
    return re.sub(r"[^A-Z0-9]+", "_", s.upper()).strip("_")


def getp(o, path):
    for k in path.split("."):
        if not isinstance(o, dict) or k not in o:
            return None
        o = o[k]
    return o


def germplasm(r, kind):
    """A BrAPI Germplasm object. MCPD descriptors are these same fields."""
    origin = r.get("origin")
    return {
        "germplasmDbId": ("APPL_SCN_" if kind == "scion_cultivar"
                          else "APPL_RTS_") + slug(r["preferred_name"]),
        "germplasmName": r["preferred_name"],            # MCPD ACCENAME
        "defaultDisplayName": r["preferred_name"],
        "commonCropName": "Apple",                       # MCPD CROPNAME
        "genus": "Malus",                                # MCPD GENUS
        "species": "domestica" if kind == "scion_cultivar" else None,
        "speciesAuthority": "Borkh." if kind == "scion_cultivar" else None,
        "subtaxa": None,
        "subtaxaAuthority": None,
        "countryOfOriginCode": ISO3.get(origin),         # MCPD ORIGCTY
        "pedigree": r.get("parentage"),                  # MCPD ANCEST
        "synonyms": [{"synonym": a, "type": "alias"}
                     for a in (r.get("aliases") or [])],  # MCPD OTHERNUMB
        "accessionNumber": None,                         # MCPD ACCENUMB
        "acquisitionDate": None,                         # MCPD ACQDATE
        "biologicalStatusOfAccessionCode": None,         # MCPD SAMPSTAT
        "biologicalStatusOfAccessionDescription": None,
        "germplasmPUI": None,                            # MCPD PUID
        "instituteCode": None,                           # MCPD INSTCODE
        "instituteName": None,
        "donors": [],
        "storageTypes": [],                              # MCPD STORAGE
        "seedSource": None,
        "seedSourceDescription": None,
        "germplasmOrigin": [],
        "germplasmPreprocessing": None,
        "breedingMethodDbId": None,
        "breedingMethodName": None,
        "collection": None,
        "documentationURL": None,
        "taxonIds": [],
        "externalReferences": [],
        "additionalInfo": {
            "entityType": kind,
            "legacyId": r["id"],
            "countryOfOriginVerbatim": origin,
            "recordBasis": ("Cultivar-level literature record, not a genebank "
                            "accession. Accession-level MCPD fields are null "
                            "because no accession exists."),
            **({"remarks": r["note"]} if r.get("note") else {}),
        },
    }


def values_for(r, gdbid, kind):
    """One GermplasmAttributeValue per recorded value, with its source."""
    out = []
    for e in r["evidence"]:
        prov = {
            "documentId": DOCID.get(e["source_file"], "UNKNOWN"),
            "sourceFile": e["source_file"],
            "page": e["page"],
            "region": e["region"],
            "grade": e["grade"],
            "sourceHeld": e["source_held"],
            "verbatimText": e["quote"],
            **({"note": e["note"]} if e.get("note") else {}),
        }
        for f in e["fields"]:
            if f in PASSPORT:
                continue                      # lives on the Germplasm object
            if f.startswith("traits."):
                name = define(f[7:], "Agronomic",
                              "Rootstock trait as described by the source.")
            elif f.startswith("quantitative."):
                name = define(f[13:], "Biotic stress",
                              "Quantitative disease measurement.")
            elif f in PATH:
                name = PATH[f]
            else:
                raise SystemExit("unmapped evidence path: " + f)
            v = getp(r, f)
            if v is None:
                continue
            out.append({
                "germplasmDbId": gdbid,
                "germplasmName": r["preferred_name"],
                "attributeDbId": "ATTR_" + slug(name),
                "attributeName": name,
                "value": v,
                "determinedDate": None,
                "externalReferences": [],
                "additionalInfo": {"provenance": prov},
            })
    return out


# -------------------------------------------------------------------- build
cult = json.loads((ROOT / "cultivars.json").read_text(encoding="utf-8"))
rs = json.loads((ROOT / "rootstocks.json").read_text(encoding="utf-8"))
dis = json.loads((ROOT / "diseases.json").read_text(encoding="utf-8"))

germ, vals = [], []
for r in cult["records"]:
    g = germplasm(r, "scion_cultivar")
    germ.append(g)
    vals += values_for(r, g["germplasmDbId"], "scion_cultivar")
for r in rs["records"]:
    g = germplasm(r, "rootstock")
    germ.append(g)
    vals += values_for(r, g["germplasmDbId"], "rootstock")

attrs = [{**a, "attributeDbId": "ATTR_" + slug(a["attributeName"])}
         for a in ATTR.values()]

HEAD = {"schema_version": "2.0", "standard": "BrAPI v2.1"}

(OUT / "germplasm.json").write_text(json.dumps({
    **HEAD,
    "$comment": ("BrAPI v2.1 Germplasm. The FAO/Bioversity MCPD v2.1 "
                 "descriptors are merged into this object by the v2.1 "
                 "specification, so MCPD is not a second format: ACCENAME is "
                 "germplasmName, ORIGCTY is countryOfOriginCode, ANCEST is "
                 "pedigree, and so on. Accession-level MCPD fields are null "
                 "throughout because these are literature records, not "
                 "genebank holdings."),
    "result": {"data": germ},
}, ensure_ascii=False, indent=1), encoding="utf-8")

(OUT / "germplasmattributes.json").write_text(json.dumps({
    **HEAD,
    "$comment": ("BrAPI v2.1 GermplasmAttribute. attributePUI points at the "
                 "external term where one is verified. It is null for every "
                 "UPOV character because we do not hold TG/14 or TG/163 and "
                 "will not assert a character number we have not read."),
    "result": {"data": attrs},
}, ensure_ascii=False, indent=1), encoding="utf-8")

(OUT / "germplasmattributevalues.json").write_text(json.dumps({
    **HEAD,
    "$comment": ("BrAPI v2.1 GermplasmAttributeValue. One row per recorded "
                 "value. additionalInfo.provenance carries the document, page, "
                 "region, confidence grade and the verbatim sentence the value "
                 "was read from. A value with no row simply was not recorded."),
    "result": {"data": vals},
}, ensure_ascii=False, indent=1), encoding="utf-8")

# diseases: BrAPI has no pest or disease object, so this one stays outside it
pests = []
for r in dis["records"]:
    code = EPPO.get(r["id"])
    o = dict(r)
    o["eppo_code"] = code
    o["eppo_url"] = ("https://gd.eppo.int/taxon/" + code) if code else None
    pests.append(o)
(OUT / "pests_diseases.json").write_text(json.dumps({
    "schema_version": "2.0",
    "standard": "EPPO codes; not BrAPI",
    "$comment": ("BrAPI v2.1 has no pest or disease object, so this file is "
                 "not BrAPI. It is keyed to EPPO codes, which is what the "
                 "germplasm attribute rows point at. 17 of 18 codes are still "
                 "null."),
    "records": pests,
}, ensure_ascii=False, indent=1), encoding="utf-8")

print("Germplasm                :", len(germ))
print("GermplasmAttribute       :", len(attrs))
print("GermplasmAttributeValue  :", len(vals))
print("pests/diseases (non-BrAPI):", len(pests))
print("attributePUI filled      :",
      sum(1 for a in attrs if a["attributePUI"]), "of", len(attrs))
