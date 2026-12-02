"""The alert engine.

No test here touches the network. The forecast is a seam, so every rule is
checked against days we state outright, and the one test that needs a real
payload uses a captured one.
"""
import datetime
import json

import pytest

from varta import alerts, catalogue, reactions
from varta.web import portal

APRIL = datetime.date(2026, 4, 10)        # calendar: bud break, flowering
JULY = datetime.date(2026, 7, 10)         # calendar: rapid fruit growth
JANUARY = datetime.date(2026, 1, 10)      # calendar: nothing, dormant
OCTOBER = datetime.date(2026, 10, 10)     # calendar: leaf fall
NOVEMBER = datetime.date(2026, 11, 10)    # calendar: nothing, but not yet bare

PLOT = alerts.Plot("t", "Test plot", 33.6, 74.9, cultivar="Ambri")
BARE = alerts.Plot("b", "No variety named", 33.6, 74.9)


def day(on, tmin=10.0, tmax=22.0, rain=0.0, code=1, snow=0.0):
    return alerts.Day(on=on, tmin_c=tmin, tmax_c=tmax, rain_mm=rain, code=code,
                      snow_cm=snow)


# --- snow load -------------------------------------------------------------

def test_the_same_snowfall_is_a_different_event_in_leaf_and_bare():
    """The whole point of the rule. 20 cm on a tree still holding leaves is a
    broken orchard; the same fall in January is an ordinary Kashmiri week."""
    leafy = alerts.rule_snow_load(PLOT, day(OCTOBER, snow=20.0))
    assert leafy and leafy[0].rule == "snow.load.in.leaf"
    assert alerts.rule_snow_load(PLOT, day(JANUARY, snow=20.0)) == []
    deep = alerts.rule_snow_load(PLOT, day(JANUARY, snow=40.0))
    assert deep and deep[0].rule == "snow.load.bare"


def test_november_snow_is_read_as_falling_on_a_tree_in_leaf():
    """The calendar's last named stage is leaf fall in October, and a tree is
    not bare the day the table runs out -- November is when the branch-breaking
    falls actually arrive."""
    out = alerts.rule_snow_load(PLOT, day(NOVEMBER, snow=16.0))
    assert out and out[0].rule == "snow.load.in.leaf"


def test_the_snow_threshold_declares_that_nobody_published_it():
    """Every other figure in this module names a document and a page. This one
    cannot, and must say so rather than borrowing someone else's authority."""
    out = alerts.rule_snow_load(PLOT, day(OCTOBER, snow=20.0))
    assert "not a published" in out[0].source_file
    assert out[0].page is None


def test_a_dusting_raises_nothing():
    assert alerts.rule_snow_load(PLOT, day(OCTOBER, snow=2.0)) == []
    assert alerts.rule_snow_load(PLOT, day(OCTOBER, snow=0.0)) == []


# --- the figures come from the catalogue, not from this module -------------

def test_every_threshold_is_read_from_the_catalogue():
    """A rule may not carry its own copy of a number. If the norm is missing
    the rule must fail loudly, because the alternative is inventing it."""
    with pytest.raises(KeyError):
        alerts._n("no.such.norm")


def test_the_frost_figure_is_the_one_the_document_states():
    n = alerts._n("blossom.kill.temperature.pop")
    assert n["value"]["max"] == -2.2
    assert n["page"] == 12
    out = alerts.rule_frost_at_bloom(PLOT, day(APRIL, tmin=-3.0))
    assert out and out[0].source_file.endswith("POP-High-Density-Apple.pdf")
    assert out[0].page == 12


# --- the stage gate --------------------------------------------------------

def test_the_stage_calendar_is_the_one_in_the_catalogue():
    cal = alerts.stage_calendar()
    assert "flowering" in cal[4]
    assert cal[8] == cal[9] == "harvest"
    # the table runs bud break to leaf fall, and names no dormant month
    assert 1 not in cal and 12 not in cal
    assert alerts.calendar_source() == (
        "mentor doc/POP-High-Density-Apple.pdf", 27)


def test_a_hard_frost_in_january_raises_nothing():
    """There is no blossom in January. The reading is real; the warning would
    not be."""
    assert alerts.rule_frost_at_bloom(PLOT, day(JANUARY, tmin=-15.0)) == []
    assert alerts.rule_bees(PLOT, day(JANUARY, tmax=1.0)) == []
    assert alerts.rule_pollen_germination(PLOT, day(JANUARY, tmax=1.0)) == []


def test_the_same_frost_in_april_does_raise_one():
    out = alerts.rule_frost_at_bloom(PLOT, day(APRIL, tmin=-3.0))
    assert len(out) == 1
    assert out[0].rule == "frost.at.bloom"
    assert "-3.0" in out[0].measured
    assert "bud break, flowering" in out[0].only_if


def test_an_alert_that_depends_on_the_stage_says_so():
    """The stage is read off a published calendar, not observed. Every alert
    that leans on it has to carry that, or it claims to know the trees."""
    for rule, d in ((alerts.rule_frost_at_bloom, day(APRIL, tmin=-5.0)),
                    (alerts.rule_bees, day(APRIL, tmax=3.0)),
                    (alerts.rule_pollen_germination, day(APRIL, tmax=10.0)),
                    (alerts.rule_colour_development, day(JULY, tmax=30.0))):
        out = rule(PLOT, d)
        assert out, rule.__name__
        assert out[0].only_if and "calendar" in out[0].only_if


def test_colour_is_not_judged_before_there_is_fruit():
    assert alerts.rule_colour_development(PLOT, day(APRIL, tmax=30.0)) == []
    assert alerts.rule_colour_development(PLOT, day(JULY, tmax=30.0))


# --- the rules themselves --------------------------------------------------

def test_frost_fires_only_below_the_stated_limit():
    assert alerts.rule_frost_at_bloom(PLOT, day(APRIL, tmin=-2.1)) == []
    assert alerts.rule_frost_at_bloom(PLOT, day(APRIL, tmin=-2.2))


def test_bees_are_reported_as_restricted_or_as_not_flying():
    slow = alerts.rule_bees(PLOT, day(APRIL, tmax=10.0))
    stop = alerts.rule_bees(PLOT, day(APRIL, tmax=3.0))
    assert "not working properly" in slow[0].headline.lower()
    assert "fly at all" in stop[0].headline.lower()
    assert alerts.rule_bees(PLOT, day(APRIL, tmax=16.0)) == []


def test_pollen_is_worded_differently_above_and_below_the_optimum():
    lo = alerts.rule_pollen_germination(PLOT, day(APRIL, tmax=12.0))[0]
    hi = alerts.rule_pollen_germination(PLOT, day(APRIL, tmax=30.0))[0]
    assert lo.worse == "low" and hi.worse == "high"
    assert "cold" in lo.headline.lower() and "hot" in hi.headline.lower()
    assert alerts.rule_pollen_germination(PLOT, day(APRIL, tmax=24.0)) == []


def test_hail_fires_on_the_two_codes_that_mean_hail():
    assert alerts.rule_hail(PLOT, day(JULY, code=96))
    assert alerts.rule_hail(PLOT, day(JULY, code=99))
    assert alerts.rule_hail(PLOT, day(JULY, code=95)) == []   # storm, no hail
    assert alerts.rule_hail(PLOT, day(JANUARY, code=99)) == []  # bare tree


def test_the_hail_alert_offers_the_three_nets_the_document_lists():
    out = alerts.rule_hail(PLOT, day(JULY, code=96))[0]
    for colour in ("white", "grey", "black"):
        assert colour in out.detail
    assert "25%" in out.detail          # black, from the catalogue
    assert out.page == 25


# --- disease, and the limits of what we can say ----------------------------

def test_rain_warns_only_where_susceptibility_is_actually_recorded():
    out = alerts.rule_wet_spell(PLOT, day(APRIL, rain=5.0))
    assert len(out) == 1 and out[0].rule == "wet.spell.scab"
    assert "susceptible" in out[0].headline

    resistant = alerts.Plot("p", "Prima plot", 33.6, 74.9, cultivar="Prima")
    assert alerts.rule_wet_spell(resistant, day(APRIL, rain=5.0)) == []

    assert alerts.rule_wet_spell(BARE, day(APRIL, rain=5.0)) == []
    assert alerts.rule_wet_spell(PLOT, day(APRIL, rain=0.0)) == []


def test_the_rain_alert_does_not_pretend_to_an_infection_model():
    """The record names leaf wetness but gives no hours. The alert has to say
    that rather than supply a figure of its own."""
    out = alerts.rule_wet_spell(PLOT, day(APRIL, rain=5.0))[0]
    assert "not stated" in out.detail
    assert "leaf wetness" in out.detail


def test_alternaria_is_not_treated_as_rain_driven():
    """Its record gives mite feeding as the favourable condition. Tying it to
    rain would be our invention, and a poster draft once made that claim."""
    driven = reactions.rain_driven(alerts._records()["diseases"])
    assert "alternaria_blotch" not in driven
    assert "scab" in driven


def test_the_engine_and_the_counter_read_reactions_the_same_way():
    """Two copies of this rule would drift. They are one copy; this says so."""
    assert portal._rain_driven() == reactions.rain_driven(
        alerts._records()["diseases"])
    assert portal._is_resistant is reactions.is_resistant


# --- the registry ----------------------------------------------------------

def test_a_variety_the_catalogue_does_not_hold_is_reported_not_swallowed():
    bad = alerts.Plot("x", "Typo plot", 33.6, 74.9, cultivar="Red Delicius")
    problems = alerts.check_plots([bad])
    assert problems and "not in cultivars.json" in problems[0]


def test_a_variety_with_no_recorded_reaction_is_also_reported():
    """Silence from the disease rule means unrecorded, not safe."""
    p = alerts.Plot("y", "Quiet plot", 33.6, 74.9,
                    cultivar="Red Delicious (Silver Spur)")
    assert catalogue.resolve(alerts._records()["cultivars"],
                             p.cultivar) is not None
    assert any("unrecorded, not safe" in m for m in alerts.check_plots([p]))


def test_the_shipped_registry_is_clean_except_for_what_is_unrecorded():
    for m in alerts.check_plots(alerts.load_plots()):
        assert "unrecorded, not safe" in m


# --- condensing ------------------------------------------------------------

def test_consecutive_days_become_one_spell_with_the_worst_reading():
    days = [day(APRIL + datetime.timedelta(days=i), tmax=t)
            for i, t in enumerate((12.0, 5.0, 9.0))]
    out = [a for a in alerts.evaluate(PLOT, days) if a.rule == "bee.activity"]
    assert len(out) == 1
    assert out[0].days == 3
    assert out[0].until == APRIL + datetime.timedelta(days=2)
    assert "5.0" in out[0].measured and "worst" in out[0].measured


def test_a_gap_splits_the_spell():
    days = [day(APRIL, tmax=5.0),
            day(APRIL + datetime.timedelta(days=5), tmax=5.0)]
    out = [a for a in alerts.evaluate(PLOT, days) if a.rule == "bee.activity"]
    assert len(out) == 2 and all(a.days == 1 for a in out)


def test_the_worst_day_is_the_hottest_when_heat_is_the_problem():
    days = [day(JULY + datetime.timedelta(days=i), tmax=t)
            for i, t in enumerate((26.0, 33.0, 28.0))]
    out = [a for a in alerts.evaluate(PLOT, days)
           if a.rule == "colour.development"]
    assert len(out) == 1 and "33.0" in out[0].measured


def test_one_day_is_left_as_one_day():
    out = alerts.evaluate(PLOT, [day(APRIL, tmin=-4.0)])
    frost = [a for a in out if a.rule == "frost.at.bloom"][0]
    assert frost.days == 1 and frost.until is None
    assert frost.when == APRIL.isoformat()
    assert "worst" not in frost.measured


# --- not saying it twice ---------------------------------------------------

def test_a_warning_already_sent_is_not_sent_again(tmp_path):
    st = alerts.State(tmp_path / "state.json")
    first = alerts.evaluate(PLOT, [day(APRIL, tmin=-4.0)])
    assert st.unseen(first) == first
    st.record(first)

    st2 = alerts.State(tmp_path / "state.json")
    assert st2.unseen(first) == []
    # a different date is a different warning
    later = alerts.evaluate(PLOT, [day(APRIL + datetime.timedelta(days=3),
                                       tmin=-4.0)])
    assert st2.unseen(later) == later


def test_state_is_keyed_on_the_day_warned_about_not_the_day_sent(tmp_path):
    """A frost on Thursday shows up in six successive forecasts. It is one
    frost and should be announced once."""
    st = alerts.State(tmp_path / "s.json")
    thursday = alerts.evaluate(PLOT, [day(APRIL, tmin=-4.0)])
    st.record(thursday)
    assert st.unseen(alerts.evaluate(PLOT, [day(APRIL, tmin=-4.0)])) == []


def test_old_entries_are_pruned_on_when_they_were_sent(tmp_path):
    """And not on the date they warned about -- pruning on that deletes the
    entry a replay has just written, so the same warning is new every run."""
    st = alerts.State(tmp_path / "s.json")
    now = datetime.datetime.now(datetime.timezone.utc)
    st.sent = {
        "p|r|2000-01-01": (now - datetime.timedelta(days=400)).isoformat(),
        "p|r|1999-01-01": now.isoformat(),      # long-past date, sent today
    }
    st.prune()
    assert list(st.sent) == ["p|r|1999-01-01"]


# --- the forecast ----------------------------------------------------------

#: Captured from api.open-meteo.com for 33.598 N 74.894 E, trimmed to three
#: days. Kept so the parser is tested without the network.
PAYLOAD = {
    "latitude": 33.6, "longitude": 74.875, "elevation": 2081.0,
    "daily": {
        "time": ["2026-11-09", "2026-11-10", "2026-11-11"],
        "temperature_2m_min": [6.5, 6.3, 6.2],
        "temperature_2m_max": [15.2, 16.0, 13.4],
        "precipitation_sum": [0.0, 0.3, 0.4],
        "weather_code": [45, 51, 51],
    },
}


def test_the_forecast_is_parsed_into_days():
    days = alerts._parse_forecast(PAYLOAD)
    assert len(days) == 3
    assert days[0].on == datetime.date(2026, 11, 9)
    assert days[0].tmax_c == 15.2
    assert days[2].rain_mm == 0.4
    assert days[1].code == 51


def test_a_missing_field_is_none_not_a_guess():
    thin = {"daily": {"time": ["2026-11-09"], "temperature_2m_max": [15.2]}}
    d = alerts._parse_forecast(thin)[0]
    assert d.tmax_c == 15.2
    assert d.tmin_c is None and d.rain_mm is None and d.code is None
    # and a rule handed a None reading says nothing rather than crashing
    assert alerts.rule_frost_at_bloom(PLOT, d) == []
    assert alerts.rule_bees(PLOT, d) == []


def test_run_uses_the_fetcher_it_is_given(tmp_path):
    called = []

    def fake(lat, lon, days):
        called.append((lat, lon, days))
        return [day(APRIL, tmin=-4.0)]

    got = alerts.run([PLOT], 7, state=alerts.State(tmp_path / "s.json"),
                     sinks=(), fetch=fake)
    assert called == [(33.6, 74.9, 7)]
    assert any(a.rule == "frost.at.bloom" for a in got)


def test_the_jsonl_sink_writes_one_object_per_alert(tmp_path):
    out = tmp_path / "log.jsonl"
    alerts.jsonl_sink(out)(alerts.evaluate(PLOT, [day(APRIL, tmin=-4.0)]))
    rows = [json.loads(ln)
            for ln in out.read_text(encoding="utf-8").splitlines()]
    assert rows and rows[0]["rule"] == "frost.at.bloom"
    assert rows[0]["source_file"].endswith("POP-High-Density-Apple.pdf")
    assert rows[0]["page"] == 12
