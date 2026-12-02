"""Render the page of a source paper that a claim came from, with the
sentence highlighted.

A triple like `Ambri susceptible_to apple scab` is not interpretable on its
own -- it asks the reader to trust the extraction. Showing the actual page,
with the actual sentence marked, removes that ask entirely: the reader checks
the claim against the paper in one glance.

Only files that are cited by an edge can be rendered. The whitelist is built
from the graph itself, so this cannot be turned into a way to read arbitrary
files off the machine.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from varta import kg

CORPUS = Path(__file__).resolve().parents[3] / "project papers"

#: Yellow with enough alpha to read through. PyMuPDF wants 0-1 floats.
HIGHLIGHT = (0.98, 0.86, 0.22)


@lru_cache(maxsize=1)
def _index() -> dict[str, Path]:
    """Map every cited filename to a real path under the corpus."""
    cited = {e.source_file for e in kg.load_all() if e.source_file}
    found: dict[str, Path] = {}
    if not CORPUS.exists():
        return found
    for p in CORPUS.rglob("*"):
        if p.is_file() and p.name in cited:
            found.setdefault(p.name, p)
    return found


def available(filename: str) -> bool:
    return filename in _index()


def _chunks(sentence: str) -> list[str]:
    """Search fragments, longest first.

    PDF text layers break lines mid-word and insert hyphens, so a whole
    sentence almost never matches verbatim. Searching several medium-length
    fragments finds most of it and degrades gracefully when it does not.
    """
    s = " ".join(sentence.split())
    s = re.sub(r"(\w)- (\w)", r"\1\2", s)          # rejoin "fol- lowed"
    out = [s] if len(s) < 90 else []
    words = s.split()
    for size in (12, 8, 5):
        for i in range(0, len(words), size):
            frag = " ".join(words[i:i + size])
            if len(frag) > 18:
                out.append(frag)
        if out:
            break
    return out


@lru_cache(maxsize=256)
def render(filename: str, page_no: int, sentence: str,
           zoom: float = 2.0) -> tuple[bytes, int, bool]:
    """Return (png_bytes, page_number, whether the sentence was located)."""
    import pymupdf

    path = _index().get(filename)
    if path is None:
        raise FileNotFoundError(filename)

    doc = pymupdf.open(path)
    try:
        idx = max(0, min(int(page_no) - 1, doc.page_count - 1))
        page = doc[idx]

        hits = []
        for frag in _chunks(sentence):
            try:
                hits = page.search_for(frag, quads=False)
            except Exception:
                hits = []
            if hits:
                break

        for r in hits:
            annot = page.add_highlight_annot(r)
            annot.set_colors(stroke=HIGHLIGHT)
            annot.update(opacity=0.45)

        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return pix.tobytes("png"), idx + 1, bool(hits)
    finally:
        doc.close()
