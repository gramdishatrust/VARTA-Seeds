"""Run the weather alerts for every registered plot.

One pass. Meant for a scheduler -- once a day is right, since the rules read a
daily forecast and the state file stops the same warning going out twice.

    py -3.11 scripts/29_alerts.py                 # the next 7 days, to screen
    py -3.11 scripts/29_alerts.py --days 10
    py -3.11 scripts/29_alerts.py --log out.jsonl # and append each one
    py -3.11 scripts/29_alerts.py --replay 2026-04-01 2026-04-30

--replay reads the same provider's record of what actually happened instead of
the forecast, which is how the rules were checked: real April weather, not
numbers chosen to make them look good. It writes nothing to the state file.
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from varta import alerts  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--days", type=int, default=7,
                    help="how far ahead to look (default 7)")
    ap.add_argument("--plots", type=pathlib.Path, default=None,
                    help="the registry (default data/plots.json)")
    ap.add_argument("--log", type=pathlib.Path, default=None,
                    help="append each alert to this file as JSON lines")
    ap.add_argument("--state", type=pathlib.Path, default=None,
                    help="the file recording what has already been sent")
    ap.add_argument("--replay", nargs=2, metavar=("START", "END"),
                    help="check against what actually happened, not the "
                         "forecast; changes no state")
    args = ap.parse_args()

    plots = alerts.load_plots(args.plots)
    sinks = [alerts.console_sink]
    if args.log:
        sinks.append(alerts.jsonl_sink(args.log))

    if args.replay:
        start, end = args.replay
        total = 0
        for plot in plots:
            days = alerts.history(plot.lat, plot.lon, start, end)
            found = alerts.evaluate(plot, days)
            total += len(found)
            if found:
                for sink in sinks:
                    sink(found)
        print(f"{len(plots)} plots, {start} to {end}: {total} alerts "
              f"(nothing recorded as sent -- this was a replay)")
        return 0

    fresh = alerts.run(plots, args.days,
                       state=alerts.State(args.state), sinks=sinks)
    if not fresh:
        stage = alerts.stage_calendar()
        import datetime
        here = stage.get(datetime.date.today().month)
        print("Nothing to report."
              + ("" if here else
                 " The crop-stage calendar has the trees dormant this month, "
                 "so every rule that depends on a stage is off."))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
