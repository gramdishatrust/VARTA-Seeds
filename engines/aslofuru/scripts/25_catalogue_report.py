"""What the catalogue holds, what it is missing, and where it disagrees.

Run this after every extraction pass. The three things worth watching are the
fill rate per attribute, how much of it is Kashmir-measured rather than
transferred, and any field where two sources contradict each other.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from varta import catalogue as C  # noqa: E402


def table(title: str, records: list[C.Record]) -> None:
    print(f"\n{'=' * 74}\n{title}  --  {len(records)} records\n{'=' * 74}")
    cov = C.coverage(records)
    n = len(records)
    print(f"{'attribute':44} {'filled':>10} {'local':>10}")
    print("-" * 74)
    for path, c in cov.items():
        bar = f"{c['filled']}/{n}"
        loc = f"{c['local']}/{n}"
        flag = "  <- none local" if c["local"] == 0 else ""
        print(f"{path:44} {bar:>10} {loc:>10}{flag}")


def sources(records: list[C.Record]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in records:
        for e in r.evidence:
            out[e.source_file] = out.get(e.source_file, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def main() -> int:
    rs = C.rootstocks()
    cv = C.cultivars()

    table("ROOTSTOCKS", rs)
    table("CULTIVARS", cv)

    print(f"\n{'=' * 74}\nWHERE IT CAME FROM\n{'=' * 74}")
    for label, recs in (("rootstocks", rs), ("cultivars", cv)):
        print(f"\n{label}:")
        for src, n in sources(recs).items():
            print(f"  {n:3}  {src}")

    print(f"\n{'=' * 74}\nEVIDENCE GRADE AND REGION\n{'=' * 74}")
    for label, recs in (("rootstocks", rs), ("cultivars", cv)):
        grades: dict[str, int] = {}
        local = trans = 0
        for r in recs:
            for e in r.evidence:
                grades[e.grade] = grades.get(e.grade, 0) + 1
                local, trans = (local + 1, trans) if e.is_local else (local, trans + 1)
        g = "  ".join(f"{k} {v}" for k, v in sorted(grades.items()))
        print(f"  {label:11} {g}    |  local {local}  transferred {trans}")

    print(f"\n{'=' * 74}\nCONTRADICTIONS -- for a human to settle\n{'=' * 74}")
    found = False
    for r in rs + cv:
        for f in r.conflicts():
            found = True
            print(f"\n  {r.preferred_name}  .  {f}")
            for e in r.sources_for(f):
                print(f"     {e.region:22} grade {e.grade}  "
                      f"{Path(e.source_file).name} p{e.page}")
                if e.note:
                    print(f"       note: {e.note}")
    if not found:
        print("  none")

    print(f"\n{'=' * 74}\nWHAT IS STILL EMPTY\n{'=' * 74}")
    for label, recs in (("rootstocks", rs), ("cultivars", cv)):
        empties = [r.preferred_name for r in recs if len(r.evidence) <= 1]
        print(f"  {label:11} records resting on a single source: "
              f"{len(empties)}/{len(recs)}")
    cvc = C.coverage(cv)
    missing = [p for p in ("chill_requirement_hours", "reaction.scab",
                           "reaction.alternaria_blotch",
                           "reaction.powdery_mildew")
               if cvc.get(p, {}).get("filled", 0) < len(cv)]
    print("\n  cultivar attributes the recommender needs but does not have "
          "for every record:")
    for p in missing:
        have = cvc.get(p, {}).get("filled", 0)
        print(f"    {p:36} {have}/{len(cv)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
