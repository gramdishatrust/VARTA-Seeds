"""Load, validate and query the VARTA-Seeds knowledge graph.

Design rule carried through from ontology.py: an edge is only as good as its
provenance. Every query here can be filtered by minimum evidence grade, and
the default for anything that feeds a recommendation is "scorable only"
(A/B/C). D and X edges remain in the graph so the system can *show* a grower
that a widely repeated claim is poorly evidenced -- which is the point of the
paper -- but they never contribute weight.
"""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import networkx as nx

from .ontology import Edge, EvidenceGrade, Provenance, RelationType

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


@dataclass
class GraphReport:
    """What the graph contains and what is wrong with it."""

    n_edges: int
    n_nodes: int
    grade_counts: dict[str, int]
    unheld_sources: list[str]
    corrections: list[str]
    problems: list[str]

    @property
    def n_scorable(self) -> int:
        return sum(self.grade_counts.get(g, 0) for g in ("A", "B", "C"))

    @property
    def scorable_fraction(self) -> float:
        return self.n_scorable / self.n_edges if self.n_edges else 0.0

    def summary(self) -> str:
        lines = [
            f"nodes {self.n_nodes}   edges {self.n_edges}",
            "grades " + "  ".join(f"{g}={self.grade_counts.get(g, 0)}"
                                  for g in ("A", "B", "C", "D", "X")),
            f"scorable {self.n_scorable}/{self.n_edges} "
            f"({self.scorable_fraction:.0%})",
        ]
        if self.unheld_sources:
            lines.append(f"sources NOT held ({len(self.unheld_sources)}): "
                         + "; ".join(sorted(self.unheld_sources)))
        if self.corrections:
            lines.append(f"citation corrections applied: {len(self.corrections)}")
        if self.problems:
            lines.append(f"PROBLEMS ({len(self.problems)}):")
            lines += [f"  - {p}" for p in self.problems]
        return "\n".join(lines)


def load_edges(path: Path | None = None) -> list[Edge]:
    """Read edges.csv into typed Edge objects."""
    path = path or DATA_DIR / "edges.csv"
    edges: list[Edge] = []
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            note = row.get("note", "")
            # Reviewed edges carry the study region as a "[Kashmir] ..."
            # prefix on the note. Seed triples have none, which leaves region
            # empty -- and empty is NOT treated as local (see Provenance).
            region = ""
            if note.startswith("["):
                region = note[1:note.index("]")] if "]" in note else ""
            prov = Provenance(
                citation=row["citation"],
                grade=EvidenceGrade(row["grade"]),
                source_held=row["source_held"] == "True",
                note=note,
                correction=row.get("correction", ""),
                region=row.get("region") or region,
            )
            edges.append(Edge(
                subject=row["subject"],
                relation=RelationType(row["relation"]),
                object=row["object"],
                provenance=prov,
                value=row.get("value", ""),
                source_file=row.get("citation", ""),
                evidence_page=int(row.get("evidence_page") or 0),
                evidence_sentence=row.get("evidence_sentence", ""),
            ))
    return edges


def load_all() -> list[Edge]:
    """Seed triples plus human-reviewed extracted edges."""
    edges = load_edges(DATA_DIR / "edges.csv")
    for extra in ("edges_extracted.csv", "edges_audit.csv"):
        path = DATA_DIR / extra
        if path.exists():
            edges += load_edges(path)
    return edges


def build(edges: list[Edge]) -> nx.MultiDiGraph:
    g = nx.MultiDiGraph()
    for e in edges:
        g.add_node(e.subject)
        g.add_node(e.object)
        g.add_edge(
            e.subject, e.object,
            key=f"{e.relation.value}|{e.provenance.citation}",
            relation=e.relation.value,
            value=e.value,
            citation=e.provenance.citation,
            grade=e.provenance.grade.value,
            source_held=e.provenance.source_held,
            weight=e.weight,
            note=e.provenance.note,
            correction=e.provenance.correction,
        )
    return g


def report(edges: list[Edge], g: nx.MultiDiGraph) -> GraphReport:
    problems: list[str] = []
    for e in edges:
        problems.extend(e.validate())
    return GraphReport(
        n_edges=len(edges),
        n_nodes=g.number_of_nodes(),
        grade_counts=dict(Counter(e.provenance.grade.value for e in edges)),
        unheld_sources=sorted({e.provenance.citation for e in edges
                               if not e.provenance.source_held}),
        corrections=[e.provenance.correction for e in edges if e.provenance.correction],
        problems=problems,
    )


def query(
    edges: list[Edge],
    subject: str | None = None,
    relation: RelationType | None = None,
    scorable_only: bool = True,
) -> list[Edge]:
    """Filter edges. Defaults to scorable-only -- the safe default for anything
    that will be shown to a grower as a recommendation."""
    out = edges
    if subject is not None:
        out = [e for e in out if e.subject.lower() == subject.lower()]
    if relation is not None:
        out = [e for e in out if e.relation is relation]
    if scorable_only:
        out = [e for e in out if e.provenance.grade.usable_for_recommendation]
    return out
