"""What the portal serves beyond the evidence ledger.

Three things were added after the first version of the front end:

  * the winter-chill surface we computed ourselves, sampled at the point;
  * the hard limits -- chill and soil pH -- which the weighted land score
    cannot express, because a weighted score lets a strong factor cover for a
    weak one and these two cannot be covered for;
  * the four catalogue files, which answer "what IS this plant" where the
    evidence graph answers "what has been proven about it".

Everything here carries its source file and page, the same rule the catalogue
loader enforces.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from varta import catalogue, reactions, site

OUTPUTS = Path(__file__).resolve().parents[2] / "outputs"
CAT = Path(__file__).resolve().parents[2] / "data" / "catalogue"

#: Two published lapse rates disagree by 0.08 degC per 100 m, which is worth
#: about 35 chill hours. We sample both and report the span rather than
#: picking a winner we cannot justify.
#: Measured conditions only. The 2045-2059 projections were computed and the
#: rasters are still on disk, but they are not read here: a grower deciding
#: what to plant this season needs what the land does now, and a projected
#: figure standing beside a measured one invites them to be read as the same
#: kind of number. Restoring them is a matter of adding the keys back.
CHILL_RUNS = {
    "today": ("chill_historical_fayaz_0.50.tif",
              "chill_historical_chelsa_0.42.tif"),
}

CHILL_LABEL = {"today": "2000–2014"}


# --- the chill surface ------------------------------------------------------

def chill_at(lat: float, lon: float) -> dict:
    """Chill hours at one point, each period as a low-high span.

    Returns an empty dict when the point falls outside the computed surface,
    which stops downstream code inventing a number for it.
    """
    out = {}
    for key, files in CHILL_RUNS.items():
        vals = [v for v in (site._sample(OUTPUTS / f, lon, lat) for f in files)
                if v is not None]
        if not vals:
            continue
        out[key] = {"low": round(min(vals)), "high": round(max(vals)),
                    "label": CHILL_LABEL[key]}
    return out


# --- the official rules -----------------------------------------------------

@lru_cache(maxsize=1)
def _agronomy() -> dict:
    import json
    raw = json.loads((CAT / "agronomy.json").read_text(encoding="utf-8"))
    return {n["id"]: n for n in raw["norms"]}


def _cite(norm: dict) -> dict:
    return {"file": Path(norm["source_file"]).name,
            "page": norm.get("page"),
            "region": norm.get("region", "not stated"),
            "grade": norm.get("grade", "?"),
            "quote": norm.get("quote", "")}


def hard_limits(ctx, chill: dict) -> list[dict]:
    """The tests a good weighted score cannot rescue.

    The land score is compensatory: deep soil can offset a poor aspect. These
    two are not. A tree that never breaks dormancy does not care how well the
    plot scored, and below pH 5.5 fruit trees are not grown at all. So they
    are applied after the score, not folded into it as an extra weight -- we
    would have to invent a weight, and no published panel supplies one.
    """
    out = []

    n = _agronomy()["chill.requirement.pop"]
    floor = n["value"]["min"]
    today = chill.get("today")
    if today is None:
        out.append({"name": "Winter chill", "status": "unknown",
                    "detail": "The chill surface does not cover this point.",
                    "rule": f"needs at least {floor:,} hours below 7 °C",
                    "source": _cite(n)})
    else:
        lo, hi = today["low"], today["high"]
        if lo >= floor:
            st, msg = "pass", f"{lo:,}–{hi:,} hours, above the requirement."
        elif hi < floor:
            st, msg = "fail", (f"{lo:,}–{hi:,} hours, below the requirement. "
                               "Trees will not break dormancy properly here, "
                               "whatever else the land offers.")
        else:
            st, msg = "marginal", (f"{lo:,}–{hi:,} hours. The requirement "
                                   "falls inside our own uncertainty, so this "
                                   "is not a site to plant on our word alone.")
        out.append({"name": "Winter chill", "status": st, "detail": msg,
                    "rule": f"needs at least {floor:,} hours below 7 °C",
                    "source": _cite(n)})

    n = _agronomy()["soil.ph.floor.pop"]
    ph_floor = n["value"]["min"]
    if ctx.soil_ph is None:
        out.append({"name": "Soil acidity", "status": "unknown",
                    "detail": "No soil reading at this point.",
                    "rule": f"fruit trees are not grown below pH {ph_floor}",
                    "source": _cite(n)})
    else:
        ok = ctx.soil_ph >= ph_floor
        out.append({
            "name": "Soil acidity",
            "status": "pass" if ok else "fail",
            "detail": (f"pH {ctx.soil_ph:.1f}." if ok else
                       f"pH {ctx.soil_ph:.1f}, below the floor. This is not a "
                       "preference — the published guide rules it out."),
            "rule": f"fruit trees are not grown below pH {ph_floor}",
            "source": _cite(n)})

    lock = _agronomy()["soil.ph.lockout.pop"]
    if ctx.soil_ph is not None and ctx.soil_ph > lock["value"]["min"]:
        out.append({
            "name": "Micronutrient lock-out", "status": "marginal",
            "detail": (f"pH {ctx.soil_ph:.1f}. Above {lock['value']['min']} the "
                       "tree stops taking up manganese and boron even when "
                       "they are present in the soil."),
            "rule": f"uptake is impaired above pH {lock['value']['min']}",
            "source": _cite(lock)})

    return out


def verdict(su, limits: list[dict]) -> dict:
    """Two tests, reported as two, never blended into one number.

    Averaging a hard limit into the weighted score would let the score hide a
    failure, which is exactly the thing the limit exists to prevent.
    """
    failed = [l for l in limits if l["status"] == "fail"]
    marginal = [l for l in limits if l["status"] == "marginal"]
    drag = _dragging(su) if su.score is not None else []
    # What actually costs the plot its score comes first. A minor caution
    # named on its own reads as the reason, and at a site scoring 2.69 on a
    # mean temperature of 6.1 degC the pH lock-out is not the reason.
    weak = (f"The weak factors here are {', '.join(drag[:3])}."
            if drag else "")

    if failed:
        head = "Ruled out by a hard limit"
        sub = (f"The weighted score says “{su.label}”, but "
               f"{failed[0]['name'].lower()} fails and nothing offsets it.")
        tone = "bad"
    elif su.score is None:
        head, sub, tone = "Could not read this land", "", "unknown"
    elif su.score >= 2.5:
        head = su.label.capitalize()
        sub = weak or "No single factor stands out."
        if marginal:
            sub += f" {marginal[0]['name']} is also close to its limit."
        tone = "bad"
    elif marginal:
        head = su.label.capitalize() + ", with a caution"
        sub = f"{marginal[0]['name']} is close to its limit here."
        tone = "mixed"
    else:
        head = su.label.capitalize()
        sub = "No hard limit is breached at this point."
        tone = "good"
    return {"headline": head, "sub": sub, "tone": tone,
            "n_failed": len(failed), "n_marginal": len(marginal)}


# --- the catalogue ----------------------------------------------------------

@lru_cache(maxsize=1)
def _records() -> dict:
    return {k: catalogue.load(k, strict=False)
            for k in ("rootstocks", "cultivars", "diseases")}


#: Which fields are worth showing, and what to call them on screen. Anything
#: not listed is still in the JSON -- it is simply not useful at the counter.
FIELDS = {
    "cultivars": [
        ("season", "Season"),
        ("origin", "Origin"),
        ("parentage", "Parentage"),
        ("conservation_status", "Conservation status"),
        ("fruit.size", "Fruit size"),
        ("fruit.colour", "Fruit colour"),
        ("fruit.taste", "Taste"),
        ("fruit.firmness", "Firmness"),
        ("fruit.tree_habit", "Tree habit"),
        ("flowering_group", "Flowering group"),
        ("picking_time", "Picking time"),
        ("cold_storage_months", "Keeps in cold storage (months)"),
        ("chill_requirement_hours", "Winter chill it needs (hours)"),
    ],
    "rootstocks": [
        ("series", "Series"),
        ("parentage", "Parentage"),
        ("vigour_class", "Vigour"),
        ("tree_size_pct_of_standard", "Tree size, % of a standard tree"),
        ("traits.requires_support", "Needs permanent support"),
        ("traits.anchorage", "Anchorage"),
        ("traits.root_system", "Root system"),
        ("traits.precocity", "How soon it bears"),
        ("traits.productivity", "Productivity"),
        ("traits.yield_efficiency", "Yield efficiency"),
        ("traits.suckering", "Suckering"),
        ("traits.burr_knots", "Burr knots"),
        ("traits.soil_adaptability", "Soil it will take"),
        ("traits.waterlogging_tolerance", "Waterlogging"),
        ("traits.high_soil_moisture_tolerance", "Wet soil"),
        ("traits.hardiness", "Hardiness"),
        ("traits.replant_disease_tolerance", "Replant disease"),
        ("traits.requires_assured_irrigation", "Needs assured irrigation"),
        ("traits.propagation_ease", "Ease of propagation"),
        ("traits.growth_habit", "Growth habit"),
        ("recommended_for", "Recommended for"),
    ],
}

#: Which JSON holds what. Shown on screen so a reader can open the same file
#: we read, rather than taking the value on trust.
HOLDER = {
    "cultivars": "data/catalogue/cultivars.json",
    "rootstocks": "data/catalogue/rootstocks.json",
    "diseases": "data/catalogue/diseases.json",
    "agronomy": "data/catalogue/agronomy.json",
}


def _render(v) -> str:
    if v is None or v == [] or v == {}:
        return ""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    if isinstance(v, dict):
        if "min" in v and "max" in v:
            return f"{v['min']}–{v['max']}"
        return ", ".join(f"{k.replace('_', ' ')}: {_render(x)}"
                         for k, x in v.items())
    return str(v)

def plant_facts(kind: str, name: str) -> dict:
    """What the catalogue holds about one plant, each fact with its source.

    Fields we hold no value for are returned too, marked unknown. A blank row
    is the honest answer and it is also the research agenda -- hiding it would
    make the catalogue look more complete than it is.
    """
    recs = _records().get(kind, [])
    rec = catalogue.resolve(recs, name)
    if rec is None:
        return {"found": False, "rows": [], "known": 0,
                "total": len(FIELDS.get(kind, [])), "holder": HOLDER.get(kind)}

    rows, known = [], 0
    for path, label in FIELDS.get(kind, []):
        val = _render(rec.get(path))
        srcs = rec.sources_for(path) if val else []
        if val:
            known += 1
        rows.append({
            "label": label,
            "value": val,
            "sources": [{"file": Path(e.source_file).name, "page": e.page,
                         "region": e.region, "grade": e.grade,
                         "local": e.is_local, "held": e.source_held,
                         "quote": e.quote, "note": e.note} for e in srcs],
        })
    return {"found": True, "id": rec.id, "name": rec.preferred_name,
            "aliases": rec.aliases, "rows": rows,
            "known": known, "total": len(rows),
            "holder": HOLDER.get(kind),
            "conflicts": rec.conflicts()}


def properties(kind: str, name: str) -> list[dict]:
    """The recorded values the table does not already show.

    Short quotes only. A source line that reprints the whole variety row is
    not evidence a reader can use, it is the table again in prose.
    """
    rec = _find(kind, name)
    if rec is None:
        return []
    skip = IN_TABLE.get(kind, set())
    out = []
    for path, label in FIELDS.get(kind, []):
        if path in skip:
            continue
        val = _render(rec.get(path))
        if not val:
            continue
        out.append({"label": label, "value": val})
    return out


def catalogue_names() -> dict:
    """Every plant the catalogue knows, for the candidate lists."""
    r = _records()
    return {k: [x.preferred_name for x in r.get(k, [])]
            for k in ("rootstocks", "cultivars")}


def _same(a: str, b: str) -> bool:
    """Loose name match. The sources spell one rootstock several ways -- M.9,
    M-9, M9, Malling 9 -- and a strict match silently drops the link."""
    def norm(x):
        return x.lower().replace("-", "").replace(".", "").replace(" ", "")
    return norm(a) == norm(b)


#: Disease record -> the field name the plant records its own reaction under.
#: Read from varta/reactions.py so the alert engine and the counter apply one
#: rule to one set of words. The aliases keep the private names this module
#: already used.
REACTION_KEY = reactions.REACTION_KEY
RESISTANT_WORDS = reactions.RESISTANT_WORDS
SUSCEPTIBLE_WORDS = reactions.SUSCEPTIBLE_WORDS
_is_resistant = reactions.is_resistant
_reaction_key = reactions.reaction_key


@lru_cache(maxsize=1)
def _rain_driven() -> dict:
    """reaction key -> (disease name, the condition in its own words)."""
    return reactions.rain_driven(_records()["diseases"])


#: Flowering groups are written as spans -- "mid-season", "mid to late
#: season" -- so comparing them as labels is wrong: "mid to late" overlaps
#: "mid-season". Each is read as the set of windows it covers, and two
#: varieties are only said not to overlap when those sets are disjoint. On the
#: data we hold that never happens, because every stated group includes "mid".
#: That is the honest result: the source gives no basis for rejecting any
#: listed pollinizer on timing.
_WINDOWS = ("early", "mid", "late")


def _bloom_span(group: str | None) -> set:
    if not group:
        return set()
    g = group.lower()
    return {w for w in _WINDOWS if w in g}


def _blooms_overlap(a: str | None, b: str | None):
    """True, False, or None when either side is not recorded."""
    sa, sb = _bloom_span(a), _bloom_span(b)
    if not sa or not sb:
        return None
    return bool(sa & sb)


def _wet_risk(rec, ctx) -> list:
    """Diseases this plant is recorded susceptible to that the rain at this
    point makes worse. Empty unless both halves are known."""
    mm = getattr(ctx, "annual_rainfall_mm", None)
    if mm is None:
        return []
    band = _agronomy().get("rainfall.optimum.maheen", {}).get("value", {})
    top = band.get("max")
    if top is None or mm <= top:
        return []
    hits = []
    for key, (dname, cond) in _rain_driven().items():
        val = rec.get("reaction.%s" % key)
        if val and not _is_resistant(str(val)):
            hits.append((dname, str(val), cond, mm, top))
    return hits


def _series_name(group: str) -> str:
    """The bare series out of a phrase like "Malling Merton (MM) series"."""
    return group.split("(")[0].replace("series", "").strip()


def _find(kind: str, name: str):
    return catalogue.resolve(_records().get(kind, []), name)


def _ev(e) -> dict:
    return {"file": Path(e.source_file).name, "page": e.page,
            "region": e.region, "grade": e.grade, "quote": e.quote}


# --- pollination ------------------------------------------------------------

def pollination(name: str, ctx=None) -> dict:
    """Apple will not set fruit on its own pollen, so a single-variety block
    is a failed orchard however well the land scores. This is the thing a
    grower most often is not told at the counter.
    """
    rec = _find("cultivars", name)
    if rec is None:
        return {"known": False}

    listed = rec.get("pollinizers") or []
    held = [c.preferred_name for c in _records()["cultivars"]]
    rows = []
    for pn in listed:
        hit = next((h for h in held if _same(h, pn)), None)
        # The source names the group -- "Golden Delicious" -- while we hold a
        # clone of it, Golden Delicious Reinders. Saying we have no record
        # would be wrong; saying we have that exact variety would also be
        # wrong. So the link is made and labelled as a group match.
        via = None
        if hit is None:
            via = next((h for h in held
                        if h.lower().startswith(pn.lower() + " ")), None)
        row = {"name": pn, "in_catalogue": bool(hit or via),
               "catalogue_name": hit or via,
               "group_match": bool(via and not hit)}

        # Everything below needs the pollinizer's own record, so it only
        # applies to the ones we actually hold.
        prec = _find("cultivars", hit or via) if (hit or via) else None
        if prec is not None:
            # Do the two actually flower together? The source names the
            # pollinizer but never states that the groups agree, and a
            # pollinizer that blooms in a different window is no pollinizer.
            pg = prec.get("flowering_group")
            mg = rec.get("flowering_group")
            row["flowering_group"] = pg
            row["flowers_together"] = _blooms_overlap(pg, mg)
            # And can it be grown at this point at all?
            if ctx is not None:
                row["wet_risk"] = [
                    {"disease": d, "reaction": v}
                    for d, v, _c, _mm, _top in _wet_risk(prec, ctx)]
        rows.append(row)

    # The reverse link matters as much. If this variety pollinates others it
    # earns a place in the orchard even when it is not the one being sold.
    pollinates = [c.preferred_name for c in _records()["cultivars"]
                  if any(_same(x, rec.preferred_name)
                         for x in (c.get("pollinizers") or []))]

    return {
        "known": bool(listed),
        "group": rec.get("flowering_group"),
        "pollinizers": rows,
        "pollinates": pollinates,
        "holder": HOLDER["cultivars"],
        "sources": [_ev(e) for e in rec.sources_for("pollinizers")],
    }


# --- pests and diseases, per plant -----------------------------------------

def diseases_for(kind: str, name: str) -> dict:
    """The pests and diseases that name this particular plant.

    Kept with the plant rather than in a list of its own. Apple scab is not a
    property of apple, it is a property of the variety: Firdous resists it and
    Oregon Spur does not, and a grower reading about Firdous needs that on the
    same page, not in a table further down that applies to everything.
    """
    rec = _find(kind, name)
    named, general = [], 0
    res_key, sus_key = f"resistant_{kind}", f"susceptible_{kind}"

    for d in _records()["diseases"]:
        hit = grp = None
        for key, stance in ((res_key, "resists"), (sus_key, "falls to it")):
            for x in (d.get(key) or []):
                if _same(x, name) or (rec and _same(x, rec.preferred_name)):
                    hit = stance

        # Group-level claims: a source that says "Red Delicious" means the
        # whole sport family, not one clone. Kept as a group so the link shows
        # without faking an alias on every member.
        if hit is None and rec is not None:
            if kind == "cultivars":
                for g in (d.get("susceptible_cultivar_groups") or []):
                    if (_same(g, rec.preferred_name)
                            or any(_same(g, a) for a in rec.aliases)
                            or g.lower() in rec.preferred_name.lower()):
                        hit, grp = "falls to it", g
            else:
                ser = rec.get("series")
                for g in (d.get("resistant_rootstock_series") or []):
                    # Exact series match only. A substring test reads
                    # "Malling Merton (MM) series" as covering M-9, whose own
                    # record says susceptible -- an inference that flatly
                    # contradicts a measurement on the plant itself.
                    if ser and _same(ser, _series_name(g)):
                        hit, grp = "resists", g

        if hit is None:
            general += 1
            continue
        if grp:
            own = (rec.get("reaction") or {}).get(_reaction_key(d))
            if own and ("suscept" in own.lower()) == (hit == "resists"):
                # The plant's own record disagrees with the group claim. The
                # measurement on the plant wins, and the group inference is
                # dropped rather than shown beside a contradiction.
                general += 1
                continue
        named.append({
            "name": d.preferred_name, "kind": d.get("kind") or "",
            "organism": d.get("causal_organism") or "",
            "stance": hit, "via_group": grp,
            "window": _render(d.get("critical_window")),
            "favourable": _render(d.get("favourable_conditions")),
            "cultural": _render(d.get("cultural_control")),
            "monitoring": _render(d.get("monitoring_threshold")),
            "sources": sorted({Path(e.source_file).name for e in d.evidence}),
        })

    # The plant record carries its own reaction fields -- a second, separate
    # route to the same fact. Both are shown, because the two can disagree and
    # settling that is a job for a person.
    reactions = []
    if rec:
        for k, v in (rec.get("reaction") or {}).items():
            if v:
                reactions.append({
                    "name": k.replace("_", " "), "value": v,
                    "sources": [_ev(e)
                                for e in rec.sources_for(f"reaction.{k}")]})

    # A reaction on the plant's own record is the same fact arrived at from
    # the other side, and for the traditional varieties it is the ONLY side:
    # the disease file lists Oregon Spur as scab-susceptible and says nothing
    # about Ambri, whose own record does. Merge it in so one list carries
    # every disease that names this plant, however it was recorded.
    # Match through the field-name map, not by comparing strings. The
    # cross-link says "Apple scab" and the record's field is "scab"; "Woolly
    # apple aphid" and "woolly_aphid"; "Alternaria leaf blotch" and
    # "alternaria_blotch". Ad-hoc substring matching listed several of these
    # twice under two spellings.
    covered = {_reaction_key(type("D", (), {"preferred_name": d["name"]}))
               for d in named}
    by_key = {_reaction_key(d): d for d in _records()["diseases"]}
    for r in reactions:
        key = r["name"].strip().lower().replace(" ", "_")
        if key in covered:
            continue
        rec_d = by_key.get(key)
        resistant = _is_resistant(r["value"])
        named.append({
            "name": (rec_d.preferred_name if rec_d
                     else r["name"].replace("_", " ").capitalize()),
            "kind": (rec_d.get("kind") or "") if rec_d else "",
            "organism": (rec_d.get("causal_organism") or "") if rec_d else "",
            "stance": "resists" if resistant else "falls to it",
            "via_group": None, "via_record": True, "value": r["value"],
            "window": _render(rec_d.get("critical_window")) if rec_d else "",
            "favourable": (_render(rec_d.get("favourable_conditions"))
                           if rec_d else ""),
            "cultural": _render(rec_d.get("cultural_control")) if rec_d else "",
            "monitoring": (_render(rec_d.get("monitoring_threshold"))
                           if rec_d else ""),
            "sources": [x["file"] for x in r["sources"]],
        })
        general = max(0, general - 1)

    return {"named": named, "reactions": reactions, "n_general": general,
            "holder": HOLDER["diseases"]}


# --- planting systems -------------------------------------------------------

@lru_cache(maxsize=1)
def _raw_agronomy() -> dict:
    import json
    return json.loads((CAT / "agronomy.json").read_text(encoding="utf-8"))


def planting_systems(rootstock: str = "") -> list[dict]:
    """The official layouts, optionally only those naming this rootstock.

    This is what turns a rootstock into a number of trees to buy, which is the
    decision the grower is at the nursery to make.
    """
    out = []
    for sy in _raw_agronomy()["planting_systems"]:
        names = sy.get("rootstocks") or []
        if rootstock and not any(_same(n, rootstock) for n in names):
            continue
        sp = sy.get("spacing_m") or {}
        if "in_row" in sp:
            spacing = f"{sp['in_row']} m × {sp['between_row']} m"
        elif "optimum_in_row" in sp:
            spacing = (f"{sp['optimum_in_row']} m × "
                       f"{sp['optimum_between_row']} m")
        else:
            spacing = ""
        out.append({
            "name": sy["name"], "trees_per_ha": _render(sy.get("trees_per_ha")),
            "spacing": spacing,
            "rootstocks": names,
            "training": sy.get("training_system"),
            "source": _cite(sy), "holder": HOLDER["agronomy"],
        })
    return out


def crop_load() -> dict:
    b = _raw_agronomy()["crop_load_by_year"]
    return {"unit": b["unit"], "rows": b["rows"], "source": _cite(b),
            "holder": HOLDER["agronomy"]}


def irrigation() -> dict:
    b = _raw_agronomy()["irrigation_requirement"]
    return {"unit": b["unit"], "note": b.get("note", ""), "rows": b["rows"],
            "source": _cite(b), "holder": HOLDER["agronomy"]}


# --- does this plant suit this land? ---------------------------------------

#: The question a grower came in with is "can I plant this here", and it has
#: two halves: is the land wrong, or is the plant wrong? Keeping them apart
#: matters -- "change the plot" and "change the tree" are different advice and
#: cost different money.
#: Hindi for the verdicts. Kept beside the English rather than in a separate
#: file so the two cannot drift: a verdict added without its translation is
#: visible at the point of writing.
ADVICE_HI = {
    "plant": ("लगाई जा सकती है",
              "जमीन ठीक है और "
              "इस पेड़ के खिलाफ "
              "कोई दर्ज बात नहीं है।"),
    "avoid_plant": ("यह किस्म ठीक नहीं",
                    "जमीन ठीक है — "
                    "पेड़ बदलें, खेत नहीं।"),
    "avoid_site": ("यहाँ नहीं लगा सकते",
                   "जमीन खुद ठीक नहीं है, "
                   "चाहे कुछ भी लगाएँ।"),
    "avoid_both": ("यहाँ नहीं लगा सकते",
                   "जमीन और पेड़ दोनों "
                   "खिलाफ हैं।"),
    "site_marginal": ("यहाँ नहीं लगा सकते",
                      "यहाँ जमीन सीमित करती "
                      "है, पेड़ का चुनाव नहीं।"),
    "unknown_plant": ("कहने को पर्याप्त "
                      "जानकारी नहीं",
                      "जमीन ठीक है। इस पेड़ "
                      "का रिकॉर्ड नहीं है।"),
    "conditional": ("लगाई जा सकती है",
                    "एक शर्त है — "
                    "अगला कॉलम देखें।"),
    "unknown_site": ("यह जगह पढ़ी नहीं जा सकी",
                     "नक्शे इस बिंदु को "
                     "कवर नहीं करते।"),
}

ADVICE = {
    "plant": ("Plantable",
              "The land passes and nothing recorded counts against this "
              "plant."),
    "avoid_plant": ("The land is fine — this plant is the problem",
                    "Change the planting material, not the plot."),
    "avoid_site": ("Cannot plant here",
                   "The land itself is unsuitable, whatever you plant."),
    "site_marginal": ("Cannot plant here",
                      "The land is what limits this plot, not the choice of "
                      "tree."),
    "avoid_both": ("Cannot plant here", "Both the land and this plant "
                   "count against it."),
    "unknown_plant": ("Not enough recorded to say",
                      "The land passes. What is missing is a record for this "
                      "plant — usually its pollinizers, or the planting "
                      "layout it belongs in. Worth knowing before you buy."),
    # The verdict column answers yes or no. The condition attached to a yes
    # belongs in the next column, where it can be read at full length instead
    # of being crammed into a pill.
    "conditional": ("Plantable",
                    "There is a condition — see the next column."),
    "unknown_site": ("Could not read this location",
                     "The map layers do not cover this point."),
}

TONE = {"plant": "good", "conditional": "mixed", "avoid_plant": "bad",
        "avoid_site": "bad", "avoid_both": "bad", "site_marginal": "mixed",
        "unknown_plant": "unknown", "unknown_site": "unknown"}


#: How much each factor is dragging the score down, for naming the culprit.
FACTOR_NAME = {"elevation": "elevation", "temperature": "mean temperature",
               "slope": "steepness", "rainfall": "rainfall",
               "aspect": "the direction it faces", "soil_texture": "soil",
               "lulc": "what is on the ground", "chill": "winter chill"}


def _site_state(su, limits: list[dict]) -> str:
    """Whether the land itself is the problem, independent of the plant.

    Three states, not two. The published classes are highly suitable, then
    suitable, then LEAST SUITABLE, then not suitable -- and least suitable is
    not "fine". An earlier version only flagged the land at 3.5 and above,
    which meant a plot scoring 2.86 was reported as fine while every plant on
    it was blamed for the site's own shortcomings.
    """
    if su.score is None:
        return "unreadable"
    if any(l["status"] == "fail" for l in limits):
        return "fail"
    if su.score >= 3.5:
        return "fail"
    return "marginal" if su.score >= 2.5 else "ok"


def _dragging(su) -> list[str]:
    """The factors scoring worst, heaviest first -- what actually costs the
    plot its score, in the order a grower should care about."""
    bad = [(f, c) for f, c in su.classes.items() if c >= 3]
    bad.sort(key=lambda fc: (-fc[1], -su.weights.get(fc[0], 0)))
    return [FACTOR_NAME.get(f, f) for f, _ in bad]


def fit(kind: str, name: str, ctx, chill: dict,
        su=None, limits: list[dict] | None = None) -> dict:
    """A reading for one plant at one point, with the reason for every line.

    Nothing here is a prediction. Each line applies a published rule to a
    measured value and names the rule, the JSON file it is stored in, and the
    document and page it came from. Where the catalogue holds no value we say
    so rather than reaching for a plausible one: an unknown is a real answer
    at a nursery counter, and a guess that turns out wrong costs the grower
    thirty years of orchard.
    """
    rec = _find(kind, name)
    reasons: list[dict] = []

    def add(tone, text, rule="", src=None, holder=None):
        reasons.append({"tone": tone, "text": text, "rule": rule,
                        "source": src, "holder": holder})

    if rec is None:
        return {"advice": "unknown_plant", "tone": "unknown",
                "headline": "Not in the catalogue", "sub": "", "why": "",
                "reasons": [], "known": 0, "total": 0, "n_sources": 0,
                "n_diseases": 0}

    def src1(path):
        e = rec.sources_for(path)
        return _ev(e[0]) if e else None

    if kind == "cultivars":
        # Per-variety chilling requirement is deliberately NOT a factor here.
        # It is null for all fifteen varieties, so it said the same thing
        # about every one of them and drowned out the facts we do hold. The
        # gap is real and is recorded in the report; it is not a per-variety
        # reading, and repeating it fifteen times told a grower nothing.
        # Chilling still acts on the LAND, both as a weighted factor and as a
        # hard limit -- see site.WEIGHTS_CHILL and portal.hard_limits.
        cr = rec.get("chill_requirement_hours")
        today = chill.get("today")
        if cr is not None and today:
            ok = today["low"] >= cr
            add("good" if ok else "bad",
                f"Needs {cr:,} hours of winter chill; this land gives "
                f"{today['low']:,}–{today['high']:,}.",
                "the site's chill must meet the variety's own requirement",
                src1("chill_requirement_hours"), HOLDER["cultivars"])

        for dname, val, cond, mm, top in _wet_risk(rec, ctx):
            add("bad",
                f"Recorded as {val} to {dname.lower()}, and this point takes "
                f"{mm:,.0f} mm a year against an optimum topping out at "
                f"{top:,} mm.",
                f"the disease record gives its favourable condition as "
                f"{cond.split(';')[0].strip()}",
                src1("reaction.%s" % _reaction_key(
                    next(d for d in _records()["diseases"]
                         if d.preferred_name == dname))),
                HOLDER["diseases"])

        pol = pollination(rec.preferred_name, ctx)
        if pol.get("known"):
            names = ", ".join(r["name"] for r in pol["pollinizers"])
            add("mixed",
                f"Will not set fruit on its own pollen. Plant one of "
                f"{names} nearby — same flowering group "
                f"({pol['group'] or 'group not stated'}).",
                "apple is self-incompatible",
                pol["sources"][0] if pol["sources"] else None,
                HOLDER["cultivars"])

            # A pollinizer that flowers in a different window, or that this
            # ground itself works against, is not usable here.
            checked = [r for r in pol["pollinizers"]
                       if r.get("flowers_together") is not None]
            clash = [r for r in checked if r["flowers_together"] is False]
            for r in clash:
                add("bad",
                    f"{r['name']} is listed as a pollinizer but flowers "
                    f"{r['flowering_group']}, which does not overlap this "
                    f"variety's {pol['group']}.",
                    "a pollinizer must flower at the same time",
                    None, HOLDER["cultivars"])
            if checked and not clash:
                add("good",
                    f"Flowering checked against {len(checked)} of the listed "
                    f"pollinizers; all overlap this variety's "
                    f"{pol['group']}.",
                    "a pollinizer must flower at the same time",
                    None, HOLDER["cultivars"])

            # A pollinizer this ground itself works against is not usable
            # here, whatever its flowering says.
            for pr in pol["pollinizers"]:
                for w in pr.get("wet_risk") or []:
                    add("mixed",
                        f"{pr['name']}, offered as a pollinizer, is itself "
                        f"recorded {w['reaction']} to "
                        f"{w['disease'].lower()} at this rainfall.",
                        "the pollinizer has to survive the site too",
                        None, HOLDER["cultivars"])
        else:
            add("unknown",
                "No pollinizer recorded for this variety. Planted as a block "
                "on its own it would flower and set almost nothing.",
                "apple is self-incompatible", None, HOLDER["cultivars"])

        pick = rec.get("picking_time")
        store = rec.get("cold_storage_months")
        if pick:
            txt = f"Picked {pick}."
            if store:
                txt += (f" Keeps {store.get('min')}–{store.get('max')} "
                        "months in cold storage.")
            add("good", txt, "", src1("picking_time"), HOLDER["cultivars"])

    if kind == "rootstocks":
        v = rec.get("traits.requires_support")
        if v:
            add("mixed",
                "Needs permanent support. That means trellis and posts before "
                "planting, not after.",
                "dwarfing rootstocks are not self-supporting",
                src1("traits.requires_support"), HOLDER["rootstocks"])
        soil = rec.get("traits.soil_adaptability")
        if soil:
            here = (f" The soil read at this point is pH {ctx.soil_ph:.1f}."
                    if ctx.soil_ph is not None else "")
            add("good", f"Soil it will take: {soil}.{here}",
                "matched against the soil read at this point",
                src1("traits.soil_adaptability"), HOLDER["rootstocks"])
        wet = rec.get("traits.waterlogging_tolerance")
        if wet and ctx.annual_rainfall_mm and ctx.annual_rainfall_mm > 1150:
            add("mixed",
                f"Waterlogging tolerance is {wet}, and this point takes "
                f"{ctx.annual_rainfall_mm:,.0f} mm a year.",
                "above the 900–1,150 mm optimum, drainage starts to "
                "decide the rootstock",
                src1("traits.waterlogging_tolerance"), HOLDER["rootstocks"])
        irr = rec.get("traits.requires_assured_irrigation")
        if irr:
            add("mixed", "Needs assured irrigation — this is not a "
                         "rootstock for rainfed ground.", "",
                src1("traits.requires_assured_irrigation"),
                HOLDER["rootstocks"])
        sysz = planting_systems(rec.preferred_name)
        for sy in sysz:
            add("good",
                f"Fits {sy['name']}: {sy['trees_per_ha']} trees a hectare"
                + (f" at {sy['spacing']}." if sy["spacing"] else "."),
                "the official planting layouts name this rootstock",
                sy["source"], HOLDER["agronomy"])
        if not sysz:
            add("unknown",
                "No official planting layout names this rootstock, so we "
                "cannot turn it into a spacing or a number of trees.",
                "", None, HOLDER["agronomy"])

    dis = diseases_for(kind, rec.preferred_name)
    for d in dis["named"]:
        via = (f" Recorded for the {d['via_group']} group, not this clone "
               "alone." if d["via_group"] else "")
        verb = "Resists" if d["stance"] == "resists" else "Susceptible to"
        add("good" if d["stance"] == "resists" else "bad",
            f"{verb} {d['name'].lower()}.{via}",
            f"active window: {d['window']}" if d["window"] else "",
            None, HOLDER["diseases"])

    f = plant_facts(kind, rec.preferred_name)
    def first(t):
        return next((r for r in reasons if r["tone"] == t), None)

    bad, unk, mix = first("bad"), first("unknown"), first("mixed")

    # Two halves, kept apart. "Change the plot" and "change the tree" are
    # different advice and cost different money.
    land = _site_state(su, limits or []) if su is not None else "ok"
    if land == "unreadable":
        key = "unknown_site"
    elif land == "fail":
        key = "avoid_both" if bad else "avoid_site"
    elif land == "marginal":
        # The site is the binding constraint. Saying "the land is fine" here
        # and blaming the tree would send a grower to buy different trees for
        # a plot that will disappoint them whatever they plant.
        key = "avoid_both" if bad else "site_marginal"
    elif bad:
        key = "avoid_plant"
    elif unk:
        key = "unknown_plant"
    elif mix:
        key = "conditional"
    elif reasons:
        key = "plant"
    else:
        key = "unknown_plant"

    head, why = ADVICE[key]
    tone = TONE[key]

    # The finding that drove the verdict, so the row says why and not only
    # what.
    driver = (bad if key in ("avoid_plant", "avoid_both") else
              unk if key == "unknown_plant" else
              mix if key == "conditional" else None)

    # A second line, for the finding the headline had to leave out. Firdous
    # resists scab AND has no published chill requirement; a grower who came
    # in about scab needs to see the first even though the second sets the
    # colour of the pill.
    # The second line carries the most useful thing the headline left out.
    # When the verdict is "not enough recorded", the headline already says
    # that, so the line is better spent on what we DO know -- Firdous resists
    # scab, and a grower who came in about scab needs to see it.
    if key in ("avoid_site", "site_marginal", "avoid_both") and su is not None:
        drag = _dragging(su)
        if drag:
            head_extra = ", ".join(drag[:3])
            why = (f"{why} The weak factors here are {head_extra}."
                   if why else f"The weak factors here are {head_extra}.")

    good = first("good")
    if key == "unknown_plant" and good:
        sub = good["text"].split(".")[0] + "."
    elif key in ("avoid_site", "site_marginal", "avoid_both"):
        drag = _dragging(su) if su is not None else []
        lead = ("Land scores least suitable" if key == "site_marginal"
                else "Land is not suitable")
        sub = (f"{lead} — held back by {', '.join(drag[:3])}." if drag
               else ADVICE[key][1])
        if key == "avoid_both" and bad:
            sub += f" {bad['text'].split('.')[0]}."
    elif driver:
        sub = driver["text"].split(".")[0] + "."
    else:
        sub = why

    # What the reading rests on. Counted from the sources actually cited on
    # this plant, not asserted.
    n_src = len({(e["file"], e["page"])
                 for r in f["rows"] for e in r["sources"]})

    hi = ADVICE_HI.get(key, ("", ""))
    return {"advice": key, "tone": tone, "headline": head, "sub": sub,
            "headline_hi": hi[0], "why_hi": hi[1],
            "why": why, "reasons": reasons,
            "known": f["known"], "total": f["total"], "n_sources": n_src,
            "n_diseases": len(dis["named"])}


#: The few facts worth carrying in the table itself. Everything else stays
#: in the panel -- a table wide enough to hold all 21 rootstock attributes is
#: a table nobody reads.
#: Fields the table columns already cover. The panel skips them: repeating a
#: value the reader can already see is what made the panel unreadable.
IN_TABLE = {
    "cultivars": {"picking_time", "cold_storage_months", "flowering_group",
                  "pollinizers"},
    "rootstocks": {"vigour_class", "tree_size_pct_of_standard",
                   "traits.requires_support"},
}


def table_cols(kind: str, name: str) -> dict:
    rec = _find(kind, name)
    if rec is None:
        return {}
    dis = diseases_for(kind, rec.preferred_name)
    res = [d["name"] for d in dis["named"] if d["stance"] == "resists"]
    sus = [d["name"] for d in dis["named"] if d["stance"] != "resists"]

    own = {k.split("_")[0]: v
           for k, v in (rec.get("reaction") or {}).items() if v}
    for k, v in own.items():
        label = k.replace("_", " ").title()
        if not any(label.lower() in x.lower() for x in res + sus):
            (res if _is_resistant(v) else sus).append(label)

    if kind == "cultivars":
        st = rec.get("cold_storage_months") or {}
        pol = rec.get("pollinizers") or []
        return {
            "Picked": rec.get("picking_time") or "",
            "Keeps": (f"{st.get('min')}–{st.get('max')} months"
                      if st else ""),
            "Flowers": rec.get("flowering_group") or "",
            "Pollinizers": (f"{len(pol)}: " + ", ".join(pol[:2])
                            + ("…" if len(pol) > 2 else "")) if pol
                           else "none recorded",
            "Resists": ", ".join(res) or "—",
            "Susceptible to": ", ".join(sus) or "—",
        }

    sz = rec.get("tree_size_pct_of_standard") or {}
    sysz = planting_systems(rec.preferred_name)
    return {
        "Vigour": rec.get("vigour_class") or "",
        "Tree size": (f"{sz.get('min')}–{sz.get('max')}% of standard"
                      if sz else ""),
        "Support": ("needed" if rec.get("traits.requires_support")
                    else "not recorded"),
        "Trees per ha": " / ".join(str(x["trees_per_ha"]) for x in sysz)
                        or "no layout names it",
        "Resists": ", ".join(res) or "—",
        "Susceptible to": ", ".join(sus) or "—",
    }


def catalogue_stats() -> dict:
    r = _records()
    ev = sum(len(x.evidence) for recs in r.values() for x in recs)
    return {k: len(v) for k, v in r.items()} | {
        "evidence": ev,
        "norms": len(_raw_agronomy()["norms"]),
        "systems": len(_raw_agronomy()["planting_systems"]),
    }
