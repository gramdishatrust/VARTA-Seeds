# Weather alerts

The counter answers one question once: what should be planted here. A planted
orchard then asks a different question every few days — it is going to freeze
on Thursday, is anything about to be lost — and the figures that answer it are
already in the catalogue. This joins the two.

- `varta/alerts.py` — the engine
- `scripts/29_alerts.py` — one pass, for a scheduler
- `data/plots.json` — the registered plots
- `GET /api/alerts?lat=&lon=&cultivar=` — the same answer from the running app
- `deploy/varta-alerts.{service,timer}` — a daily run at 05:30

## The rules

Each reads its limit from `data/catalogue/agronomy.json` at run time. Nothing
is hard-coded in the engine, so correcting a figure in the catalogue corrects
the alert, and every alert names the document and page its limit came from.

| Rule | Fires when | Limit | Source |
|---|---|---|---|
| `frost.at.bloom` | daily minimum at or below −2.2 °C | kills fully opened blossom | POP p12 |
| `bee.activity` | daily maximum below 15 °C, or below 4.4 °C | flight restricted / inhibited | POP p12 |
| `pollen.germination` | daily maximum outside 21.1–26.7 °C | pollen germination optimum | POP p12 |
| `colour.development` | daily maximum at or above 25 °C | anthocyanin impaired above | POP p12 |
| `hail` | WMO weather code 96 or 99 | the three net specifications | POP p25 |
| `wet.spell.<disease>` | measurable rain, on a variety recorded susceptible | the disease record's own words | diseases.json |

## The stage gate

A frost warning in November is noise: there is no blossom to lose. Half these
rules only mean anything at one point in the year, so each declares the stages
it applies to and is skipped outside them.

The stage is **not observed**. Nothing here watches the trees. It is read from
the crop-stage calendar the catalogue already carries (POP p27): April is bud
break and flowering, May vegetative growth and fruit set, June and July fruit
growth, August–September harvest, October leaf fall. The months it does not
name are dormant, and every stage-dependent rule is off in them — which is why
a run today, in November, correctly reports nothing at all.

That table states its own limitation and the alerts repeat it rather than
hiding it: the month for a stage shifts with elevation, so a plot at 2,100 m
runs later than the Shalimar orchard the table was built at. **Entering the
observed stage per plot is the obvious next step** and would turn every one of
these from conditional into definite.

## Condensing

Checked against the real April 2026 record at Shopian, the rules returned
**78 alerts for one plot in one month** — 30 days below the pollen optimum, 28
days of rain on a scab-susceptible variety, 19 days of restricted bee flight.
Every one was true and correctly sourced, and together they were worthless:
something that fires every day describes the climate, it does not warn about
Thursday.

So consecutive days under one rule become one spell carrying the span, the day
count and the worst reading in it. The same month condenses to **9**, and the
one thing that mattered — a −4.2 °C frost on 9 April, during bloom — stands
out instead of being buried.

## What it does not claim

- **No infection model.** The scab record names duration of leaf wetness as
  the favourable condition but gives no number of hours, and nothing else we
  hold supplies one. The alert reports the rain, the recorded susceptibility
  and the condition in the source's own words, and stops. It is a flag to walk
  the orchard, not a spray instruction.
- **Alternaria leaf blotch is not treated as rain-driven.** Its record gives
  mite feeding as the favourable condition. Tying it to rainfall would be our
  invention. (An earlier poster draft made exactly that claim; a test now
  holds the line.)
- **Silence is not safety.** Only 10 records in the catalogue carry a scab
  reaction at all. Where a registered variety has none, the engine says so on
  every run rather than looking quiet — a quiet wet spell there means
  unrecorded, not safe.
- **A forecast is not a measurement.** Open-Meteo is a model. Each alert names
  it as the source of the reading.

## Delivery

Two sinks ship: the console and a JSON-lines file. Mail and SMS are a
deliberate omission — they need the Trust's own account, and a credential does
not belong in this repository. `State` keys what has been sent on plot, rule
and the date warned about, so a frost appearing in six successive forecasts is
announced once.

## Checking it

```
py -3.11 scripts/29_alerts.py --replay 2026-04-01 2026-04-30
```

Replays real past weather through the live rules instead of the forecast, and
records nothing. This is how the condensing figures above were obtained. The
30 tests in `tests/test_alerts.py` use stated days and a captured payload, so
the suite never depends on the network or on what the weather happens to be.
