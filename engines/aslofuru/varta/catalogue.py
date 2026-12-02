"""Cultivar and rootstock catalogue, with per-field provenance.

The knowledge graph (`kg.py`) stores *claims* as edges between entities. This
module stores *descriptors* -- the attribute sheet for each cultivar and
rootstock, of the kind a nursery catalogue or a package of practices prints.
The two are complementary: the graph answers "what has been shown about X",
the catalogue answers "what is X".

THE RULE THIS FILE ENFORCES. Every populated field must be claimed by an
evidence entry naming its source file, page, study region and grade. A record
with an unsourced value fails validation and the loader refuses it. This is
the same discipline as the graph, applied to descriptors, and it exists
because a catalogue is exactly where unsourced numbers usually accumulate.

Unknown is recorded as null, never as a guess or a genre-typical default.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DATA = Path(__file__).resolve().parents[1] / "data" / "catalogue"

#: Identity and plumbing. Lifted out of the record body entirely.
BOOKKEEPING = {"id", "preferred_name", "aliases", "evidence", "$comment"}

#: Fields that stay in the record and are readable, but assert nothing a
#: reader could check against a source, so they need no citation.
#: `kind` is our own routing label (fungal_disease, insect_pest, mite_pest,
#: viral_disease); `note` is our own editorial remark. Both are ours, and
#: keeping them out of the evidence requirement is what marks them as ours.
OURS = {"kind", "note"}


class CatalogueError(ValueError):
    """Raised when a record breaks the provenance rule."""


@dataclass
class Evidence:
    fields: list[str]
    source_file: str
    page: int | None
    region: str
    grade: str
    source_held: bool
    quote: str = ""
    note: str = ""

    @property
    def is_local(self) -> bool:
        """Kashmir-measured. Mirrors ontology.LOCAL_REGIONS deliberately."""
        return self.region.strip().lower() in {"kashmir", "jammu and kashmir"}


@dataclass
class Record:
    id: str
    preferred_name: str
    aliases: list[str]
    data: dict[str, Any]
    evidence: list[Evidence] = field(default_factory=list)

    def get(self, path: str) -> Any:
        """Read a dotted path, e.g. 'reaction.scab'. None when absent."""
        node: Any = self.data
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                return None
            node = node[part]
        return node

    def sources_for(self, path: str) -> list[Evidence]:
        """Evidence covering this path.

        A claim on a parent covers its children: an entry citing
        `tree_size_pct_of_standard` also vouches for `.min` and `.max`, since
        the source stated the range as one thing.
        """
        return [e for e in self.evidence
                if any(path == f or path.startswith(f + ".") for f in e.fields)]

    def conflicts(self) -> list[str]:
        """Fields where two evidence entries disagree in their note text.

        We cannot compare claims semantically, so this reports fields carrying
        more than one source with a note flagging a contradiction. Those are
        for a human to settle, not for the loader to silently pick a winner.
        """
        out = []
        for path in _leaf_paths(self.data):
            srcs = self.sources_for(path)
            if len(srcs) > 1 and any("CONTRADICT" in s.note.upper() for s in srcs):
                out.append(path)
        return out

    def unsourced(self) -> list[str]:
        return [p for p in _leaf_paths(self.data) if not self.sources_for(p)]


def _leaf_paths(node: Any, prefix: str = "") -> list[str]:
    """Dotted paths of every populated leaf that needs a citation.

    Nulls and empties are skipped, as are our own labels: there is nothing to
    cite for a field we assigned ourselves.
    """
    out: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k in BOOKKEEPING or k in OURS:
                continue
            out.extend(_leaf_paths(v, f"{prefix}.{k}" if prefix else k))
    elif node is not None and node != [] and node != {}:
        out.append(prefix)
    return out


def _parse(raw: dict) -> Record:
    data = {k: v for k, v in raw.items() if k not in BOOKKEEPING}
    ev = [Evidence(
        fields=e["fields"],
        source_file=e["source_file"],
        page=e.get("page"),
        region=e["region"],
        grade=e["grade"],
        source_held=e.get("source_held", False),
        quote=e.get("quote", ""),
        note=e.get("note", ""),
    ) for e in raw.get("evidence", [])]
    return Record(id=raw["id"], preferred_name=raw["preferred_name"],
                  aliases=raw.get("aliases", []), data=data, evidence=ev)


def load(name: str, strict: bool = True) -> list[Record]:
    """Load one catalogue file. `strict` refuses records with unsourced fields."""
    blob = json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))
    records = [_parse(r) for r in blob["records"]]
    if strict:
        bad = {r.id: r.unsourced() for r in records if r.unsourced()}
        if bad:
            lines = [f"  {k}: {', '.join(v)}" for k, v in bad.items()]
            raise CatalogueError(
                f"{name}.json has fields with no evidence entry:\n"
                + "\n".join(lines))
    return records


def rootstocks(strict: bool = True) -> list[Record]:
    return load("rootstocks", strict)


def cultivars(strict: bool = True) -> list[Record]:
    return load("cultivars", strict)


def resolve(records: list[Record], name: str) -> Record | None:
    """Find a record by id, preferred name or alias, case- and punctuation-
    insensitively. Nursery spelling is not consistent and never will be."""
    def norm(s: str) -> str:
        return "".join(ch for ch in s.lower() if ch.isalnum())

    target = norm(name)
    for r in records:
        if target in {norm(r.id), norm(r.preferred_name)} | {
                norm(a) for a in r.aliases}:
            return r
    return None


#: Disease fields that name a cultivar or a rootstock, and which file each
#: should resolve against.
CROSS_LINKS = {
    "resistant_cultivars": "cultivars",
    "susceptible_cultivars": "cultivars",
    "resistant_rootstocks": "rootstocks",
    "susceptible_rootstocks": "rootstocks",
}


def dangling_links(diseases: list[Record], rootstocks_: list[Record],
                   cultivars_: list[Record]) -> list[tuple[str, str, str]]:
    """Names in the disease file that resolve to nothing.

    A dangling link is not a formatting problem. It means the catalogue holds
    a claim about a plant it does not otherwise describe, so the claim can
    never reach a recommendation. Reported rather than auto-created, because
    inventing a stub record would be inventing a plant.
    """
    targets = {"cultivars": cultivars_, "rootstocks": rootstocks_}
    out = []
    for d in diseases:
        for fieldname, which in CROSS_LINKS.items():
            for name in d.get(fieldname) or []:
                if resolve(targets[which], name) is None:
                    out.append((d.preferred_name, fieldname, name))
    return out


def coverage(records: list[Record]) -> dict[str, dict[str, int]]:
    """How many records populate each field, and how many locally."""
    out: dict[str, dict[str, int]] = {}
    for r in records:
        for p in _leaf_paths(r.data):
            slot = out.setdefault(p, {"filled": 0, "local": 0})
            slot["filled"] += 1
            if any(e.is_local for e in r.sources_for(p)):
                slot["local"] += 1
    return dict(sorted(out.items()))
