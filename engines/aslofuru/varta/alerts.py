"""Daily weather alerts for a registered plot.

The counter answers one question once: what should be planted here. A planted
orchard then raises a different question every few days -- it is going to
freeze on Thursday, is anything about to be lost -- and the figures that answer
it are already in the catalogue. This module joins the two: a forecast on one
side, the published limits on the other, and a warning only where a limit is
actually crossed.

Every threshold is read from data/catalogue/agronomy.json at run time. Nothing
is hard-coded here, so correcting a figure in the catalogue corrects the alert,
and every alert can name the document and page its limit came from.

Nothing is invented to fill a gap. Where the catalogue gives no number -- how
many hours of leaf wetness start a scab infection, for one -- the alert says
what the record does say and stops there, rather than supplying an hours
figure of our own.

The growth stage is not known. The system holds no record of whether a given
plot is in bloom, in fruit, or bare, and a frost warning means something quite
different in each. So an alert that depends on the stage says so in its own
words ("if the orchard is in bloom") instead of asserting a stage it cannot
see. Entering the stage per plot is the obvious next step and would turn these
from conditional to definite.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from varta import catalogue, reactions

CAT = Path(__file__).resolve().parents[1] / "data" / "catalogue"
DATA = Path(__file__).resolve().parents[1] / "data"

#: Open-Meteo's free forecast endpoint. No key, no account, no quota to
#: manage, and it returns the four daily fields these rules need. It is a
#: model, not a station: the alert names it as the source of the reading so
#: the grower knows it is a forecast and not a measurement.
API = "https://api.open-meteo.com/v1/forecast"
DAILY = ("temperature_2m_min", "temperature_2m_max",
         "precipitation_sum", "rain_sum", "snowfall_sum", "weather_code")

#: WMO weather codes that mean thunderstorm with hail. The anti-hail net
#: figures in the catalogue are the only thing we hold that answers one.
HAIL_CODES = {96, 99}

#: Snow load, in centimetres of fall in one day.
#:
#: These two are the only numbers in this module that no document gives. The
#: catalogue holds a snow-load field on the rootstock records and it is empty
#: ("no source held"), and the Package of Practices sets no depth at which a
#: grower should go out and prop a tree. So they are ours, they are marked as
#: ours wherever the alert reports them, and they are kept here rather than in
#: the catalogue so that nothing reads them as published.
#:
#: The split is the part that matters more than the figures. Snow on a tree
#: still carrying leaves loads branches several times as heavily as the same
#: fall on a bare one, which is why the autumn storms are the ones that break
#: Kashmiri orchards rather than the deeper falls of January.
SNOW_IN_LEAF_CM = 15.0
SNOW_BARE_CM = 30.0


# --- what we are told ------------------------------------------------------

@dataclass(frozen=True)
class Plot:
    """A plot someone has registered. Only the position is required."""
    id: str
    name: str
    lat: float
    lon: float
    cultivar: str | None = None
    rootstock: str | None = None
    contact: str | None = None


@dataclass(frozen=True)
class Day:
    """One day of the forecast."""
    on: date
    tmin_c: float | None
    tmax_c: float | None
    rain_mm: float | None
    code: int | None
    #: Centimetres of snow for the day, and the rain alone in millimetres.
    #: `rain_mm` above stays everything that fell, which is what the wet-spell
    #: rule has always been checked against; these two are what the chart
    #: draws, because a day of snow is not a day of rain.
    #: Last, with defaults, so every existing caller that builds a Day
    #: positionally still works.
    snow_cm: float | None = None
    rain_only_mm: float | None = None


@dataclass(frozen=True)
class Alert:
    """One warning, carrying the figure that triggered it and its source."""
    plot_id: str
    plot_name: str
    rule: str
    on: date
    headline: str
    detail: str
    measured: str
    limit: str
    source_file: str
    page: int | None
    #: What the calendar says the trees are doing, where the rule depends on
    #: it. None when the warning holds whatever stage they are in.
    only_if: str | None = None
    #: The reading itself, so a run of days can be condensed to its worst one.
    value: float | None = None
    #: Which direction is worse, for that condensing: "low", "high" or "".
    worse: str = ""
    #: Set once days have been condensed: the last day of the run, and how
    #: many days it covers.
    until: date | None = None
    days: int = 1

    @property
    def when(self) -> str:
        if self.until and self.until != self.on:
            return (f"{self.on.isoformat()} to {self.until.isoformat()}"
                    f" ({self.days} days)")
        return self.on.isoformat()

    def line(self) -> str:
        bits = [f"{self.when}  {self.plot_name}: {self.headline}",
                f"    {self.detail}",
                f"    Reading {self.measured}; limit {self.limit} "
                f"({self.source_file}"
                + (f", p{self.page}" if self.page else "") + ")"]
        if self.only_if:
            bits.append(f"    Stage: {self.only_if}.")
        return "\n".join(bits)

    def as_dict(self) -> dict:
        d = {k: getattr(self, k) for k in
             ("plot_id", "plot_name", "rule", "headline", "detail",
              "measured", "limit", "source_file", "page", "only_if",
              "value", "days")}
        d["on"] = self.on.isoformat()
        d["until"] = self.until.isoformat() if self.until else None
        return d


# --- what the catalogue says -----------------------------------------------

_NORMS: dict | None = None


def norms() -> dict:
    """Every norm in the catalogue, by id. Read once per process."""
    global _NORMS
    if _NORMS is None:
        raw = json.loads((CAT / "agronomy.json").read_text(encoding="utf-8"))
        _NORMS = {n["id"]: n for n in raw["norms"]}
    return _NORMS


def _n(norm_id: str) -> dict:
    n = norms().get(norm_id)
    if n is None:
        raise KeyError("no norm %r in agronomy.json; the rule that wants it "
                       "cannot run without inventing the figure" % norm_id)
    return n


def _src(norm_id: str) -> tuple:
    n = _n(norm_id)
    return n.get("source_file", "unknown"), n.get("page")


_RECORDS: dict | None = None


def _records() -> dict:
    global _RECORDS
    if _RECORDS is None:
        _RECORDS = {k: catalogue.load(k, strict=False)
                    for k in ("cultivars", "rootstocks", "diseases")}
    return _RECORDS


def _plant(plot: Plot):
    if not plot.cultivar:
        return None
    return catalogue.resolve(_records()["cultivars"], plot.cultivar)


def _rain_reactions(rec) -> dict:
    """What this plant is recorded as doing against the diseases rain
    drives."""
    if rec is None:
        return {}
    out = {}
    for key, (dname, cond) in reactions.rain_driven(
            _records()["diseases"]).items():
        val = rec.get("reaction.%s" % key)
        if val:
            out[key] = (dname, str(val), cond)
    return out


def check_plots(plots: list) -> list:
    """Problems with the registry itself, as plain sentences.

    A variety the catalogue does not hold is the dangerous case: the disease
    rule simply finds nothing and says nothing, so the plot looks quiet when
    it has in fact not been checked. It is reported rather than swallowed.
    """
    out = []
    for plot in plots:
        if plot.cultivar and _plant(plot) is None:
            out.append(
                f"{plot.name}: the registry names {plot.cultivar!r}, which is "
                f"not in cultivars.json, so nothing about disease can be "
                f"checked for this plot.")
        elif plot.cultivar and not _rain_reactions(_plant(plot)):
            out.append(
                f"{plot.name}: the catalogue records no reaction for "
                f"{plot.cultivar} to any of the diseases rain drives, so a "
                f"quiet wet spell here means unrecorded, not safe.")
        if not (-90 <= plot.lat <= 90) or not (-180 <= plot.lon <= 180):
            out.append(f"{plot.name}: {plot.lat}, {plot.lon} is not a "
                       f"position on the earth.")
    return out


# --- the forecast ----------------------------------------------------------

def forecast(lat: float, lon: float, days: int = 7,
             timezone_name: str = "Asia/Kolkata",
             opener=urllib.request.urlopen) -> list[Day]:
    """The next `days` days at one point.

    `opener` is a seam for the tests: they pass a stub so the suite never
    depends on the network being up or on what the weather happens to be.
    """
    q = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon,
        "daily": ",".join(DAILY),
        "timezone": timezone_name,
        "forecast_days": days,
    })
    with opener(f"{API}?{q}", timeout=30) as r:
        payload = json.loads(r.read().decode("utf-8"))
    return _parse_forecast(payload)


def _parse_forecast(payload: dict) -> list[Day]:
    d = payload["daily"]
    out = []
    for i, iso in enumerate(d["time"]):
        def g(key):
            v = d.get(key) or []
            return v[i] if i < len(v) else None
        out.append(Day(on=date.fromisoformat(iso),
                       tmin_c=g("temperature_2m_min"),
                       tmax_c=g("temperature_2m_max"),
                       rain_mm=g("precipitation_sum"),
                       code=g("weather_code"),
                       snow_cm=g("snowfall_sum"),
                       rain_only_mm=g("rain_sum")))
    return out


#: The same provider's record of what actually happened, for checking the
#: rules against real past weather rather than against numbers we pick. Same
#: fields, same parsing, so a rule tested here is the rule that runs.
ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"


def history(lat: float, lon: float, start: str, end: str,
            timezone_name: str = "Asia/Kolkata",
            opener=urllib.request.urlopen) -> list:
    q = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon,
        "daily": ",".join(DAILY),
        "timezone": timezone_name,
        "start_date": start, "end_date": end,
    })
    with opener(f"{ARCHIVE}?{q}", timeout=60) as r:
        return _parse_forecast(json.loads(r.read().decode("utf-8")))


# --- which stage the trees are in ------------------------------------------
#
# A frost warning in November is noise: there is no blossom to lose. Half
# these rules only mean anything at one point in the year, so each declares
# the stages it applies to and is skipped outside them.
#
# The stage is not observed per plot -- nothing here watches the trees. It is
# read from the crop-stage calendar the catalogue already carries, which gives
# a month for each stage. That table states its own limitation, and the alerts
# repeat it rather than hiding it: the month for a stage varies with elevation
# and location, so a plot at 2,100 m runs later than the Shalimar orchard the
# table was built at. Entering the observed stage per plot would replace this
# with something exact; until then a published calendar is a far better gate
# than no gate, and an honest one as long as it says what it is.

MONTHS = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5,
          "june": 6, "july": 7, "august": 8, "september": 9, "october": 10,
          "november": 11, "december": 12}


def stage_calendar() -> dict:
    """month number -> the crop stage the catalogue puts in that month."""
    raw = json.loads((CAT / "agronomy.json").read_text(encoding="utf-8"))
    table = raw["irrigation_requirement"]
    out = {}
    for row in table["rows"]:
        for part in str(row["month"]).split("-"):
            m = MONTHS.get(part.strip().lower())
            if m:
                out[m] = row["crop_stage"]
    return out


def calendar_source() -> tuple:
    raw = json.loads((CAT / "agronomy.json").read_text(encoding="utf-8"))
    t = raw["irrigation_requirement"]
    return t.get("source_file", "unknown"), t.get("page")


#: The months the calendar does not name are the dormant ones -- it runs from
#: bud break to leaf fall. A leafless tree has no blossom to freeze, no fruit
#: to colour and no leaf to stay wet, so every stage-dependent rule is off.
def stage_on(day: Day) -> str | None:
    return stage_calendar().get(day.on.month)


def in_stage(day: Day, *words) -> bool:
    st = stage_on(day)
    return bool(st) and any(w in st for w in words)


#: How each stage-dependent rule is gated, and the sentence it says about the
#: gate. Keyed by the substring matched in the calendar's own stage wording.
STAGE_NOTE = ("the calendar puts this month at “%s”, though it warns that "
              "the month for a stage shifts with elevation, so a higher plot "
              "runs later")


def _only_if(day: Day) -> str:
    return STAGE_NOTE % stage_on(day)


# --- the rules -------------------------------------------------------------
#
# Each takes a plot and one day and returns any alerts that day raises. They
# are deliberately small and independent: a rule that cannot find its figure
# raises rather than guessing, and a rule that finds no exceedance says
# nothing at all.

def rule_frost_at_bloom(plot: Plot, day: Day) -> list:
    if not in_stage(day, "flowering"):
        return []
    kill = _n("blossom.kill.temperature.pop")["value"]["max"]
    if day.tmin_c is None or day.tmin_c > kill:
        return []
    f, p = _src("blossom.kill.temperature.pop")
    return [Alert(
        plot.id, plot.name, "frost.at.bloom", day.on,
        "Frost cold enough to kill open flowers",
        "Open flowers die at this temperature. Buds that have not opened "
        "yet are safe.",
        f"{day.tmin_c:.1f} °C minimum", f"below {kill} °C kills open blossom",
        f, p, only_if=_only_if(day), value=day.tmin_c, worse="low")]


def rule_bees(plot: Plot, day: Day) -> list:
    if not in_stage(day, "flowering"):
        return []
    stop = _n("bee.activity.inhibited.pop")["value"]["max"]
    slow = _n("bee.activity.restricted.pop")["value"]["max"]
    if day.tmax_c is None:
        return []
    if day.tmax_c < stop:
        nid = "bee.activity.inhibited.pop"
        head = "Too cold for bees to fly at all"
        detail = ("No flower gets pollinated on this day. One cold day is "
                  "bearable; several in a row are not.")
        lim = f"below {stop} °C bees do not fly"
    elif day.tmax_c < slow:
        nid = "bee.activity.restricted.pop"
        head = "Bees not working properly — too cold"
        detail = ("They still fly, but less. Fewer flowers get pollinated.")
        lim = f"below {slow} °C flight is restricted"
    else:
        return []
    f, p = _src(nid)
    return [Alert(plot.id, plot.name, "bee.activity", day.on, head, detail,
                  f"{day.tmax_c:.1f} °C maximum", lim, f, p,
                  only_if=_only_if(day), value=day.tmax_c, worse="low")]


def rule_pollen_germination(plot: Plot, day: Day) -> list:
    if not in_stage(day, "flowering"):
        return []
    v = _n("pollen.germination.optimum.pop")["value"]
    lo, hi = v["min"], v["max"]
    if day.tmax_c is None or lo <= day.tmax_c <= hi:
        return []
    # Below the optimum is the ordinary Kashmir case; above it is rarer and
    # means something different, so the two are worded apart.
    if day.tmax_c < lo:
        head = "Too cold for good pollination"
        detail = ("Pollen still works, only slowly. You may get fewer apples "
                  "than this tree can carry.")
    else:
        head = "Too hot for good pollination"
        detail = ("Heat damages the pollen. You may get fewer apples than "
                  "this tree can carry.")
    f, p = _src("pollen.germination.optimum.pop")
    return [Alert(plot.id, plot.name, "pollen.germination", day.on,
                  head, detail, f"{day.tmax_c:.1f} °C maximum",
                  f"{lo}–{hi} °C is the optimum", f, p,
                  only_if=_only_if(day), value=day.tmax_c,
                  worse="low" if day.tmax_c < lo else "high")]


def rule_colour_development(plot: Plot, day: Day) -> list:
    # Red colour is laid down in the weeks before picking, so this is gated on
    # the stages where fruit is actually growing or being harvested.
    if not in_stage(day, "fruit growth", "harvest"):
        return []
    limit = _n("colour.development.limit.pop")["value"]["min"]
    if day.tmax_c is None or day.tmax_c < limit:
        return []
    f, p = _src("colour.development.limit.pop")
    return [Alert(
        plot.id, plot.name, "colour.development", day.on,
        "Too warm for good red colour",
        "The fruit will colour poorly. That costs you price, not crop.",
        f"{day.tmax_c:.1f} °C maximum", f"above {limit} °C impairs colour",
        f, p, only_if=_only_if(day), value=day.tmax_c, worse="high")]


def rule_hail(plot: Plot, day: Day) -> list:
    # Hail on a bare tree in January costs nothing. From bud break to harvest
    # it costs blossom, leaf or fruit depending on when it lands.
    if day.code not in HAIL_CODES or not in_stage(
            day, "flowering", "vegetative", "fruit growth", "harvest"):
        return []
    nets = []
    for colour in ("white", "grey", "black"):
        n = _n("antihail.net.%s.pop" % colour)["value"]
        red = n["light_reduction_pct"]
        red = (f"{red['min']}–{red['max']}%" if isinstance(red, dict)
               else f"{red}%")
        life = n["lifetime_years"]
        nets.append(f"{colour} cuts light {red} and lasts "
                    f"{life['min']}–{life['max']} years")
    f, p = _src("antihail.net.white.pop")
    return [Alert(
        plot.id, plot.name, "hail", day.on,
        "Hail in the forecast",
        "Nothing can be done about it in time. It is noted so you can see "
        "how often this plot gets hail before paying for nets: "
        + "; ".join(nets) + ".",
        f"WMO weather code {day.code}", "codes 96 and 99 mean hail",
        f, p)]


def rule_wet_spell(plot: Plot, day: Day) -> list:
    """Rain on a variety recorded susceptible to a rain-driven disease.

    The catalogue names leaf wetness as the condition but gives no number of
    hours, so this does not pretend to an infection-period model. It reports
    the rain, the recorded susceptibility, and the condition in the source's
    own words, and leaves the judgement where the evidence leaves it.
    """
    # A leaf-wetness disease needs a leaf. The calendar runs bud break to leaf
    # fall; outside it the tree is bare.
    if not day.rain_mm or day.rain_mm <= 0 or stage_on(day) is None:
        return []
    rec = _plant(plot)
    if rec is None:
        return []
    out = []
    for key, (dname, val, cond) in _rain_reactions(rec).items():
        if reactions.is_resistant(val):
            continue
        out.append(Alert(
            plot.id, plot.name, "wet.spell.%s" % key, day.on,
            f"Rain, and {plot.cultivar} is recorded "
            f"{val.lower()} to {dname.lower()}",
            f"This disease spreads when leaves stay wet "
            f"({cond.split(';')[0].strip().lower()}). How many hours of leaf "
            f"wetness it needs is not stated in our sources, so walk the "
            f"orchard and look. This is not an order to spray.",
            f"{day.rain_mm:.1f} mm",
            "any measurable rain, with susceptibility recorded",
            "data/catalogue/diseases.json", None,
            only_if=_only_if(day), value=day.rain_mm, worse="high"))
    return out


def rule_snow_load(plot: Plot, day: Day) -> list:
    """Heavy snow, with enough notice to prop a tree.

    Unlike every other rule here, the trigger is not a published figure --
    see SNOW_IN_LEAF_CM. What the rule does carry from the catalogue is the
    crop calendar, and that is the part doing the work: the same fall is a
    different event depending on whether there are leaves on the tree.
    """
    if day.snow_cm is None or day.snow_cm <= 0:
        return []
    stage = stage_on(day)
    # The calendar's last named stage is leaf fall, in October. A tree is not
    # reliably bare the day the table runs out, and the table says itself that
    # a stage runs later at height -- so November is treated as a tree still
    # holding leaves, which is also when Kashmir's branch-breaking snow falls.
    in_leaf = stage is not None or day.on.month == 11
    limit = SNOW_IN_LEAF_CM if in_leaf else SNOW_BARE_CM
    if day.snow_cm < limit:
        return []
    if in_leaf:
        rule, head = "snow.load.in.leaf", "Heavy snow \u2014 branches can break"
        detail = ("Snow is coming while the trees still carry leaves, and "
                  "that is when limbs come down. Prop or tie the heavy "
                  "branches, and pick whatever is ready, before it starts.")
    else:
        rule, head = "snow.load.bare", "Heavy snow coming"
        detail = ("The trees are bare, so the load is far lighter, but an old "
                  "or wide limb can still go. Prop the ones you know are weak.")
    return [Alert(
        plot.id, plot.name, rule, day.on, head, detail,
        f"{day.snow_cm:.0f} cm of snow",
        f"{limit:.0f} cm in a day on a tree {'in leaf' if in_leaf else 'that is bare'}",
        "our own threshold, not a published one", None,
        only_if=None, value=day.snow_cm, worse="high")]


RULES = (rule_frost_at_bloom, rule_bees, rule_pollen_germination,
         rule_colour_development, rule_hail, rule_wet_spell, rule_snow_load)


def evaluate(plot: Plot, days: list, condensed: bool = True) -> list:
    """Every alert the forecast raises for one plot.

    Condensed by default, because the uncondensed answer is unusable: see
    condense() for what a month of real April weather does to it.
    """
    out = []
    for day in days:
        for rule in RULES:
            out.extend(rule(plot, day))
    return condense(out) if condensed else out


# --- a spell is one thing, not fourteen ------------------------------------

def condense(alerts: list) -> list:
    """Collapse a run of consecutive days under one rule into one spell.

    Checking the rules against the real April 2026 record at Shopian returned
    78 alerts for a single plot in a single month -- 30 days below the pollen
    optimum, 28 days of rain on a scab-susceptible variety, 19 days of
    restricted bee flight. Every one of them was true and every one was
    correctly sourced, and together they were worthless: something that fires
    every day is a description of the climate, not a warning about Thursday.

    So consecutive days under the same rule become one entry, carrying the
    span, the number of days, and the worst reading in it. A frost still
    arrives as a frost. A wet April arrives as a wet April, once.
    """
    by = {}
    for a in alerts:
        by.setdefault((a.plot_id, a.rule), []).append(a)
    out = []
    for group in by.values():
        group.sort(key=lambda a: a.on)
        run = [group[0]]
        for a in group[1:]:
            if (a.on - run[-1].on).days == 1:
                run.append(a)
            else:
                out.append(_merge(run))
                run = [a]
        out.append(_merge(run))
    out.sort(key=lambda a: (a.on, a.plot_name, a.rule))
    return out


def _merge(run: list) -> Alert:
    if len(run) == 1:
        return run[0]
    vals = [a for a in run if a.value is not None]
    pick = run[0]
    if vals:
        if run[0].worse == "low":
            pick = min(vals, key=lambda a: a.value)
        elif run[0].worse == "high":
            pick = max(vals, key=lambda a: a.value)
    worst = ("worst " if pick.worse in ("low", "high") else "")
    return Alert(
        pick.plot_id, pick.plot_name, pick.rule, run[0].on,
        pick.headline, pick.detail,
        f"{worst}{pick.measured} on {pick.on.isoformat()}",
        pick.limit, pick.source_file, pick.page, pick.only_if,
        pick.value, pick.worse, until=run[-1].on, days=len(run))


# --- not saying the same thing twice ---------------------------------------

class State:
    """What has already been sent, so a week of forecasts is not a week of
    identical warnings. Keyed by plot, rule and the date warned about -- so a
    frost on Thursday is announced once, however many days it appears in the
    forecast before it arrives."""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else DATA / "alert_state.json"
        self.sent = {}
        if self.path.exists():
            self.sent = json.loads(self.path.read_text(encoding="utf-8"))

    @staticmethod
    def key(a: Alert) -> str:
        return f"{a.plot_id}|{a.rule}|{a.on.isoformat()}"

    def unseen(self, alerts: list) -> list:
        return [a for a in alerts if self.key(a) not in self.sent]

    def record(self, alerts: list) -> None:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for a in alerts:
            self.sent[self.key(a)] = now
        self.prune()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.sent, indent=1, sort_keys=True),
                             encoding="utf-8")

    def prune(self, keep_days: int = 120) -> None:
        """Drop old entries so the file does not grow for ever.

        The cutoff is when the warning was sent, not the date it warned about.
        Pruning on the latter looks tidier and is wrong: replaying last April
        records an entry about a date already months past, which the next
        prune then deletes, so the same warning is "new" every single run.
        """
        cut = datetime.now(timezone.utc).timestamp() - keep_days * 86400
        keep = {}
        for k, v in self.sent.items():
            try:
                when = datetime.fromisoformat(v).timestamp()
            except ValueError:
                keep[k] = v          # unparseable: keep it rather than lose it
                continue
            if when >= cut:
                keep[k] = v
        self.sent = keep


# --- where they go ---------------------------------------------------------
#
# A sink takes the alerts and does something with them. Two are provided and
# neither needs an account or a credential. Sending by mail or SMS is a
# deliberate omission: it needs the Trust's own account, and a password does
# not belong in this repository.

def console_sink(alerts: list) -> None:
    for a in alerts:
        print(a.line())
        print()


def jsonl_sink(path: Path):
    def sink(alerts: list) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            for a in alerts:
                fh.write(json.dumps(a.as_dict(), ensure_ascii=False) + "\n")
    return sink


# --- the run ---------------------------------------------------------------

def load_plots(path: Path | None = None) -> list:
    p = Path(path) if path else DATA / "plots.json"
    raw = json.loads(p.read_text(encoding="utf-8"))
    return [Plot(**r) for r in raw["plots"]]


def run(plots: list, days: int = 7, state: State | None = None,
        sinks=(console_sink,), fetch=forecast) -> list:
    """One pass over every plot. Returns the alerts that were new."""
    state = state or State()
    for problem in check_plots(plots):
        print("registry: " + problem)
    fresh = []
    for plot in plots:
        alerts = evaluate(plot, fetch(plot.lat, plot.lon, days))
        fresh.extend(state.unseen(alerts))
    fresh.sort(key=lambda a: (a.on, a.plot_name, a.rule))
    if fresh:
        for sink in sinks:
            sink(fresh)
        state.record(fresh)
    return fresh
