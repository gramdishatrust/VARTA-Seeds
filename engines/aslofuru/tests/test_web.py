import csv
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from varta import site
from varta.match import Advice
from varta.web import app, portal

needs_data = pytest.mark.skipif(not (site.DATA / "dem").exists(),
                                reason="raster stack not present")

GAZ = ROOT.parent / "data" / "boundaries" / "gazetteer.json"
needs_gaz = pytest.mark.skipif(not GAZ.exists(),
                               reason="gazetteer not built")


def test_every_candidate_offered_has_a_catalogue_record():
    """The earlier version offered names only the research corpus mentioned,
    so a grower could pick one and be told nothing. If we cannot answer, we
    do not offer."""
    cults, roots = app.candidates()
    assert cults and roots
    for kind, names in (("cultivars", cults), ("rootstocks", roots)):
        for n in names:
            assert portal.plant_facts(kind, n)["found"], f"{kind}: {n}"


def test_every_reading_gives_the_reason_behind_it():
    """A verdict with no reason is an oracle. Every line must say what rule
    was applied and where the value is stored."""
    ctx = app.context(33.69, 75.01, "Kadder")
    ch = portal.chill_at(33.69, 75.01)
    for kind, names in zip(("cultivars", "rootstocks"), app.candidates()):
        for n in names:
            f = portal.fit(kind, n, ctx, ch)
            assert f["headline"], f"{kind}/{n} has no headline"
            for r in f["reasons"]:
                assert r["text"]
                assert r["holder"], (
                    f"{kind}/{n}: a line with no JSON file behind it")
                assert r["holder"].endswith(".json")


@needs_data
def test_report_payload_is_json_serialisable():
    import json
    ctx = app.context(33.69, 75.01, "Kadder")
    su = site.score_site(ctx)
    ch = portal.chill_at(33.69, 75.01)
    cults, roots = app.candidates()
    payload = {"site": app.site_json(ctx, su),
               "chill": ch,
               "limits": portal.hard_limits(ctx, ch),
               "cultivars": [app.plant_json("cultivars", c, ctx, ch)
                             for c in cults],
               "rootstocks": [app.plant_json("rootstocks", r, ctx, ch)
                              for r in roots]}
    json.loads(json.dumps(payload))


def test_per_variety_chill_is_not_a_reading_when_nobody_has_measured_it():
    """It is null for all fifteen, so it said the same thing about every one
    of them and drowned out the facts we do hold. Chilling still acts on the
    LAND -- as a weighted factor and as a hard limit -- which is where we
    actually have a measurement."""
    ctx = app.context(33.69, 75.01, "Kadder")
    ch = portal.chill_at(33.69, 75.01)
    for n in app.candidates()[0]:
        for r in portal.fit("cultivars", n, ctx, ch)["reasons"]:
            assert "chill" not in r["text"].lower(), (
                f"{n}: a per-variety chill line survived")
    assert "chill" in site.WEIGHTS_CHILL
    ctx2 = app.context(33.69, 75.01, "Kadder")
    assert any("chill" in l["name"].lower()
               for l in portal.hard_limits(ctx2, ch))


def test_a_row_shows_what_is_known_when_the_verdict_is_an_unknown():
    """Firdous has no pollinizer recorded but does resist scab. The headline
    already says "not enough recorded"; the second line is better spent on
    the fact a grower came in for."""
    ctx = app.context(33.69, 75.01, "Kadder")
    ch = portal.chill_at(33.69, 75.01)
    su = site.score_site(ctx, site.WEIGHTS_CHILL)
    f = portal.fit("cultivars", "Firdous", ctx, ch, su,
                   portal.hard_limits(ctx, ch))
    assert f["advice"] == "unknown_plant"
    assert "scab" in f["sub"].lower()


def test_disease_resistance_is_attached_to_the_variety_not_to_apple():
    """Firdous resists scab and Oregon Spur does not. A list of apple diseases
    that ignores the variety is useless at the counter."""
    res = portal.diseases_for("cultivars", "Firdous")
    sus = portal.diseases_for("cultivars", "Oregon Spur")
    assert any(d["stance"] == "resists" and "scab" in d["name"].lower()
               for d in res["named"])
    assert any(d["stance"] == "falls to it" and "scab" in d["name"].lower()
               for d in sus["named"])


def test_a_group_level_disease_claim_is_labelled_as_one():
    """The source says "Red Delicious", meaning the sport family. Attaching
    that to one clone silently as if it were measured on it would be wrong."""
    d = portal.diseases_for("cultivars", "Red Delicious (Silver Spur)")
    hits = [x for x in d["named"] if x["via_group"]]
    assert hits, "the group-level link should be found"
    assert all(x["via_group"] for x in hits)


def test_pollination_is_answered_or_declared_missing():
    """A single-variety block sets almost nothing, however good the land."""
    p = portal.pollination("Gala Redlum")
    assert p["known"] and p["pollinizers"]
    assert p["sources"], "the pollinizer list must cite where it came from"
    assert portal.pollination("Firdous")["known"] is False, (
        "Firdous genuinely has no pollinizer recorded; do not invent one")


def test_a_rootstock_maps_to_a_number_of_trees_or_says_it_cannot():
    mm = portal.planting_systems("MM 106")
    assert mm and all(s["trees_per_ha"] for s in mm)
    assert all(s["source"]["page"] for s in mm)
    assert portal.planting_systems("Paron") == [], (
        "no official layout names Paron; do not guess one")


def test_unrecorded_catalogue_fields_are_returned_blank_not_dropped():
    """A missing attribute is the research agenda. Hiding the row would make
    the catalogue look more complete than it is."""
    f = portal.plant_facts("rootstocks", "M.9")
    assert f["found"] and f["known"] < f["total"]
    blank = [r for r in f["rows"] if not r["value"]]
    assert blank, "M.9 has fields nobody has recorded; they should still show"
    assert all(not r["sources"] for r in blank), "a blank row cannot cite one"


def test_every_populated_catalogue_fact_shown_carries_a_source():
    for kind, names in portal.catalogue_names().items():
        for n in names:
            f = portal.plant_facts(kind, n)
            assert f["holder"].endswith(".json")
            for row in f["rows"]:
                if row["value"]:
                    assert row["sources"], f"{kind}/{n}: {row['label']}"


def test_no_research_paper_ledger_reaches_the_front_end():
    """The paper view was removed. It should be gone from the server, not
    merely hidden in the page."""
    src = Path(app.__file__).read_text(encoding="utf-8")
    for gone in ("/api/page", "edge_json", "match_json", "CITATION",
                 "WHY_NO_PAGE_IMAGES", "snapshot"):
        assert gone not in src, f"{gone} still in app.py"
    ui = (Path(app.__file__).parent / "static" / "index.html").read_text(
        encoding="utf-8")
    for gone in ("CHANNELS", "has_snapshot", "srcbtn", "api/page"):
        assert gone not in ui, f"{gone} still in index.html"


@needs_gaz
def test_gazetteer_covers_the_apple_districts():
    g = app.gazetteer()
    for d in ("Anantnag", "Baramulla", "Kulgam", "Shupiyan", "Srinagar",
              "Pulwama", "Kupwara", "Badgam", "Bandipore", "Ganderbal"):
        assert d in g["districts"], d


@needs_gaz
def test_every_village_has_usable_coordinates():
    g = app.gazetteer()
    n = 0
    for d, dv in g["districts"].items():
        for t, vs in dv["tehsils"].items():
            for v in vs:
                assert 32.0 <= v["lat"] <= 35.2, (d, t, v)
                assert 73.0 <= v["lon"] <= 77.0, (d, t, v)
                assert v["n"].strip()
                n += 1
    assert n > 4000, "gazetteer looks truncated"


@needs_gaz
def test_approximate_tehsil_assignment_is_flagged():
    """A village placed in a tehsil by proximity rather than by an official
    code must say so -- otherwise the UI implies an authority it lacks."""
    g = app.gazetteer()
    flags = {v["a"] for dv in g["districts"].values()
             for vs in dv["tehsils"].values() for v in vs}
    assert flags <= {0, 1}
    assert 1 in flags, "expected some proximity-assigned villages"


@needs_gaz
def test_map_paths_cover_every_gazetteer_district():
    from varta.web import mapsvg
    g = app.gazetteer()
    m = mapsvg.districts_svg(tuple(sorted(g["districts"])))
    assert {d["name"] for d in m["districts"]} == set(g["districts"])
    for d in m["districts"]:
        assert d["d"].startswith("M") and d["d"].endswith("Z")


@needs_gaz
def test_map_projection_places_a_known_point_inside_the_canvas():
    from varta.web import mapsvg
    g = app.gazetteer()
    m = mapsvg.districts_svg(tuple(sorted(g["districts"])))
    p = m["proj"]
    x = p["ox"] + (74.8833 - p["minx"]) * p["scale"]      # Shalimar
    y = p["oy"] + (p["maxy"] - 34.1333) * p["scale"]
    assert 0 < x < m["width"] and 0 < y < m["height"]


# --- what the portal added after the first version --------------------------

def test_chill_is_read_at_a_point_and_spans_both_lapse_rates():
    """Two published lapse rates disagree. Reporting one of them as a single
    number would hide a choice we cannot justify."""
    c = portal.chill_at(33.69, 75.01)
    assert "today" in c, "the computed chill surface should cover Kulgam"
    assert c["today"]["low"] < c["today"]["high"]


def test_only_measured_chill_reaches_the_tool():
    """The 2045-2059 projections are deliberately not read. A projected
    figure sitting beside a measured one gets read as the same kind of
    number, and a grower is deciding what to plant this season."""
    assert set(portal.CHILL_RUNS) == {"today"}
    assert set(portal.chill_at(33.69, 75.01)) == {"today"}
    ctx = app.context(33.69, 75.01, "Kadder")
    for lim in portal.hard_limits(ctx, portal.chill_at(33.69, 75.01)):
        assert "2050" not in lim["name"] and "2050" not in lim["detail"]


def test_a_hard_limit_is_not_averaged_into_the_weighted_score():
    """The whole point of a limit is that a good score cannot rescue it."""
    ctx = app.context(33.69, 75.01, "Kadder")
    su = site.score_site(ctx)
    good = replace(ctx, soil_ph=6.2)
    bad = replace(ctx, soil_ph=4.9)          # below the published pH floor
    assert portal.verdict(su, portal.hard_limits(good, {}))["n_failed"] == 0
    v = portal.verdict(su, portal.hard_limits(bad, {}))
    assert v["n_failed"] >= 1
    assert v["tone"] == "bad", "a failed limit must override a good score"
    assert su.label in ("highly suitable", "suitable"), (
        "the weighted score itself is unchanged -- the two tests stay separate")


def test_every_hard_limit_names_the_document_it_came_from():
    ctx = app.context(33.69, 75.01, "Kadder")
    for lim in portal.hard_limits(ctx, portal.chill_at(33.69, 75.01)):
        assert lim["source"]["file"].endswith(".pdf")
        assert lim["source"]["page"], f"{lim['name']} cites no page"
        assert lim["source"]["quote"]


def test_unrecorded_catalogue_fields_are_returned_blank_not_dropped():
    """A missing attribute is the research agenda. Hiding the row would make
    the catalogue look more complete than it is."""
    f = portal.plant_facts("rootstocks", "M.9")
    assert f["found"] and f["known"] < f["total"]
    blank = [r for r in f["rows"] if not r["value"]]
    assert blank, "M.9 has fields nobody has recorded; they should still show"
    assert all(not r["sources"] for r in blank), "a blank row cannot cite one"


def test_every_populated_catalogue_fact_shown_carries_a_source():
    for kind, names in portal.catalogue_names().items():
        for n in names:
            for row in portal.plant_facts(kind, n)["rows"]:
                if row["value"]:
                    assert row["sources"], f"{kind}/{n}: {row['label']}"



def test_a_group_level_pollinizer_is_linked_but_labelled_as_a_group():
    """The source says "Golden Delicious"; we hold the clone Golden Delicious
    Reinders. Claiming we have no record is wrong, and claiming we have that
    exact variety is also wrong."""
    rows = {r["name"]: r for r in portal.pollination("Gala Redlum")["pollinizers"]}
    gd = rows["Golden Delicious"]
    assert gd["in_catalogue"] and gd["group_match"]
    assert gd["catalogue_name"] == "Golden Delicious Reinders"
    assert not rows["Granny Smith"]["group_match"], (
        "an exact name must not be dressed up as a group match")
    assert not rows["Braeburn"]["in_catalogue"], (
        "Braeburn is genuinely absent; do not invent a link")


def test_a_series_claim_does_not_leak_to_a_different_series():
    """"Malling Merton (MM) series" resists woolly aphid. M-9 is Malling, not
    Malling Merton, and its own record says susceptible. A substring match
    silently reversed that."""
    m9 = portal.diseases_for("rootstocks", "M-9")["named"]
    woolly = [d for d in m9 if "aphid" in d["name"].lower()]
    assert woolly and woolly[0]["stance"] == "falls to it"
    for n in ("M9-T339", "M9-T337", "M-7"):
        d = portal.diseases_for("rootstocks", n)["named"]
        assert not [x for x in d if "aphid" in x["name"].lower()], (
            f"{n} is Malling, not Malling Merton")
    mm = portal.diseases_for("rootstocks", "MM 106")["named"]
    assert [x for x in mm if "aphid" in x["name"].lower()], (
        "a real MM rootstock should still pick the series claim up")


def test_a_group_inference_never_overrides_the_plant_s_own_record():
    """A measurement on the plant beats an inference from its family."""
    for n in portal.catalogue_names()["rootstocks"]:
        rec = portal._find("rootstocks", n)
        for d in portal.diseases_for("rootstocks", n)["named"]:
            if not d["via_group"]:
                continue
            own = (rec.get("reaction") or {}).get(portal.REACTION_KEY.get(
                d["name"], ""))
            if own:
                assert ("suscept" in own.lower()) == (
                    d["stance"] == "falls to it"), f"{n} / {d['name']}"


def test_the_verdict_separates_a_bad_plot_from_a_bad_plant():
    """"Change the plot" and "change the tree" are different advice and cost
    different money. A single combined score cannot say which one applies."""
    ctx = app.context(33.69, 75.01, "Kadder")
    ch = portal.chill_at(33.69, 75.01)
    su = site.score_site(ctx)

    ok = portal.hard_limits(ctx, ch)
    bad_land = portal.hard_limits(replace(ctx, soil_ph=4.9), ch)

    # good land, plant with a recorded susceptibility
    assert portal.fit("cultivars", "Oregon Spur", ctx, ch,
                      su, ok)["advice"] == "avoid_plant"
    # bad land, plant with nothing against it
    assert portal.fit("cultivars", "Gala Redlum", ctx, ch,
                      su, bad_land)["advice"] == "avoid_site"
    # bad land AND a bad plant must not read as merely one of the two
    assert portal.fit("cultivars", "Oregon Spur", ctx, ch,
                      su, bad_land)["advice"] == "avoid_both"


def test_every_verdict_key_has_wording_a_grower_can_read():
    for key, (head, why) in portal.ADVICE.items():
        assert head and key in portal.TONE
        assert head[0].isupper()


def test_a_row_says_why_and_not_only_what():
    ctx = app.context(33.69, 75.01, "Kadder")
    ch = portal.chill_at(33.69, 75.01)
    su = site.score_site(ctx)
    lim = portal.hard_limits(ctx, ch)
    for kind, names in zip(("cultivars", "rootstocks"), app.candidates()):
        for n in names:
            f = portal.fit(kind, n, ctx, ch, su, lim)
            assert f["sub"], f"{kind}/{n} gives a verdict with no reason"


def test_least_suitable_land_is_not_reported_as_fine():
    """A plot scoring 2.86 was being called fine while every plant on it was
    blamed for the site's own shortcomings. "Least suitable" is a published
    class and it is not "fine"."""
    ctx = app.context(34.67057, 74.67495, "Bagtor")      # 2,354 m, 6.1 degC
    ch = portal.chill_at(34.67057, 74.67495)
    su = site.score_site(ctx, site.WEIGHTS_CHILL)
    lim = portal.hard_limits(ctx, ch)
    assert 2.5 <= su.score < 3.5 and su.label == "least suitable"
    assert portal._site_state(su, lim) == "marginal"
    for n in app.candidates()[0]:
        f = portal.fit("cultivars", n, ctx, ch, su, lim)
        assert f["advice"] in ("site_marginal", "avoid_both"), (
            f"{n}: the land is least suitable and must not read as fine")
        assert "land is fine" not in f["headline"]


def test_a_site_verdict_names_the_factor_that_is_dragging_it():
    """"This land is the problem" is not actionable on its own. The grower
    needs to know which factor, heaviest first."""
    ctx = app.context(34.67057, 74.67495, "Bagtor")
    ch = portal.chill_at(34.67057, 74.67495)
    su = site.score_site(ctx, site.WEIGHTS_CHILL)
    drag = portal._dragging(su)
    assert drag[0] == "mean temperature", (
        "6.1 degC is below the 6.5 degC dormancy floor and carries the "
        "heaviest weight of the failing factors")
    f = portal.fit("cultivars", "Gala Redlum", ctx, ch, su,
                   portal.hard_limits(ctx, ch))
    assert "mean temperature" in f["sub"]


def test_good_land_still_reads_as_good_land():
    """The fix must not swing the other way and blame every site."""
    ctx = app.context(33.69, 75.01, "Kadder")
    ch = portal.chill_at(33.69, 75.01)
    su = site.score_site(ctx, site.WEIGHTS_CHILL)
    lim = portal.hard_limits(ctx, ch)
    assert portal._site_state(su, lim) == "ok"
    assert portal._dragging(su) == []
    assert portal.fit("cultivars", "Oregon Spur", ctx, ch,
                      su, lim)["advice"] == "avoid_plant"


def test_a_reaction_is_read_in_the_source_s_own_words():
    """MM 106 is recorded as "free from" woolly aphid. Reading only for the
    word "resist" filed that as susceptible -- the exact opposite."""
    assert portal._is_resistant("free from")
    assert portal._is_resistant("almost immune")
    assert portal._is_resistant("essentially immune")
    assert portal._is_resistant("moderately resistant")
    assert not portal._is_resistant("moderately susceptible")
    assert not portal._is_resistant("highly susceptible")
    mm = {d["name"]: d["stance"]
          for d in portal.diseases_for("rootstocks", "MM 106")["named"]}
    assert mm["Woolly apple aphid"] == "resists"


def test_no_plant_lists_the_same_disease_twice():
    """One disease reaches a plant by two routes -- the disease file's
    cross-link and the plant's own record. They spell it differently
    ("Apple scab" against "scab"), and naive matching showed both."""
    for kind, names in portal.catalogue_names().items():
        for n in names:
            got = [d["name"] for d in portal.diseases_for(kind, n)["named"]]
            assert len(got) == len(set(got)), f"{kind}/{n}: {got}"


def test_a_disease_recorded_only_on_the_plant_still_reaches_the_panel():
    """The disease file says nothing about Ambri; Ambri's own record says it
    is scab-susceptible. The panel must not report "nothing recorded"."""
    d = portal.diseases_for("cultivars", "Ambri")["named"]
    assert [x for x in d if "scab" in x["name"].lower()
            and x["stance"] == "falls to it"]
    assert all(x.get("value") for x in d if x.get("via_record"))

