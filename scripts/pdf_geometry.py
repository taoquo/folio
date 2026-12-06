#!/usr/bin/env python3
"""folio PDF geometry gate

Measures a built PDF for the two defects a page count cannot see: text that
leaves the page, and text that sits on top of other text.

The measurement reads the artifact. A template can be correct and a document
can still overflow, because what overflows is the content the template was
given, and only the finished page knows which of the two happened. So this
module takes a PDF and nothing else: no template, no fixture, no box tree.

Word boxes come from `pdftotext -bbox`, which Poppler already provides, so no
new dependency is introduced, and they are read through the one primitive the
inspector and the spacing probe already use.

Only text is measured. A rule, an image or a diagram that leaves the page is
not seen here, and a page whose words are all inside the page is not thereby
a well-composed page.

Usage:
    python3 scripts/pdf_geometry.py dist/documents/report.pdf
    python3 scripts/pdf_geometry.py assets/examples/*.pdf --format json
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from artifact_inspector import Word, words_by_page  # noqa: E402

# Poppler reports a word box to 0.01 pt. Across the built examples the smallest
# real overhang was 0.22 pt and every other was 2.33 pt or more, so anything
# under a tenth of a point is the box's rounding and not ink off the page.
PAGE_TOLERANCE = 0.1

# Two word boxes collide when they share this much of the smaller box's area.
# Measured over 114 corpus fixtures and the 14 published examples, the largest
# overlap that is not a defect is 0.296 -- an unfilled slot's wording pressing
# on the word before it -- and the smallest that is one is 0.527. The threshold
# sits between the two, nearer the middle than to either.
COLLISION_SHARE = 0.40

# ...and when they overlap by more than this on both axes. A sliver is not a
# collision: two words whose boxes touch along an edge share almost no area,
# and kerning between neighbours is a fraction of a point.
COLLISION_AXIS = 0.5

# How many defects the text report lists before it says how many more there
# are. The JSON report carries all of them.
LISTED_DEFECTS = 12

Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class Defect:
    """One word that is off the page or under another word."""

    kind: str  # "page-overflow" | "collision"
    page: int  # 1-based
    text: str
    box: Box
    detail: str

    def to_json(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "page": self.page,
            "text": self.text,
            "box": [round(value, 2) for value in self.box],
            "detail": self.detail,
        }


@dataclass
class GeometryReport:
    path: str
    pages: int = 0
    words: int = 0
    page_sizes: list[tuple[float, float]] = field(default_factory=list)
    ink: list[Box | None] = field(default_factory=list)
    defects: list[Defect] = field(default_factory=list)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and not self.defects

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "path": self.path,
            "ok": self.ok,
            "pages": self.pages,
            "words": self.words,
            "page_sizes": [[round(w, 2), round(h, 2)] for w, h in self.page_sizes],
            "ink": [[round(v, 2) for v in box] if box else None for box in self.ink],
            "defects": [defect.to_json() for defect in self.defects],
        }
        if self.error:
            out["error"] = self.error
        return out


def _box(word: Word) -> Box:
    return (word.x_min, word.y_min, word.x_max, word.y_max)


def _area(word: Word) -> float:
    return max(word.x_max - word.x_min, 0.0) * max(word.y_max - word.y_min, 0.0)


def _collisions(words: list[Word]) -> list[tuple[Word, Word, float]]:
    """Word pairs that sit on each other, with the share of the smaller one covered.

    A sweep down the page rather than every pair against every other: words are
    taken in order of their top edge, and only those whose bottom edge is still
    below the current word's top can overlap it. On a text page that leaves a
    handful of candidates per word instead of thousands.
    """
    ordered = sorted(words, key=lambda word: (word.y_min, word.x_min))
    active: list[Word] = []
    found: list[tuple[Word, Word, float]] = []
    for word in ordered:
        active = [other for other in active if other.y_max - word.y_min > COLLISION_AXIS]
        for other in active:
            overlap_x = min(word.x_max, other.x_max) - max(word.x_min, other.x_min)
            overlap_y = min(word.y_max, other.y_max) - max(word.y_min, other.y_min)
            if overlap_x <= COLLISION_AXIS or overlap_y <= COLLISION_AXIS:
                continue
            smaller = min(_area(word), _area(other))
            if smaller <= 0:
                continue
            share = overlap_x * overlap_y / smaller
            if share >= COLLISION_SHARE:
                # The word that started higher is reported as the one covered,
                # so a defect names the same word whichever order they came in.
                found.append((other, word, share))
        active.append(word)
    return found


def measure(pdf: Path) -> GeometryReport:
    """Measure one built PDF. A PDF that cannot be read does not pass."""
    report = GeometryReport(path=str(pdf))
    try:
        pages, sizes = words_by_page(pdf)
    except Exception as exc:  # noqa: BLE001 - any failure to read is a failed gate
        report.error = f"{type(exc).__name__}: {exc}"
        return report

    for index, (words, (width, height)) in enumerate(zip(pages, sizes, strict=True), 1):
        report.pages += 1
        report.words += len(words)
        report.page_sizes.append((width, height))
        if width <= 0 or height <= 0:
            report.error = f"page {index} has no measurable size"
            return report
        if not words:
            report.ink.append(None)
            continue
        report.ink.append((
            min(word.x_min for word in words),
            min(word.y_min for word in words),
            max(word.x_max for word in words),
            max(word.y_max for word in words),
        ))

        for word in words:
            past = max(-word.x_min, -word.y_min, word.x_max - width, word.y_max - height)
            if past > PAGE_TOLERANCE:
                report.defects.append(Defect(
                    kind="page-overflow", page=index, text=word.text, box=_box(word),
                    detail=f"{past:.2f}pt past the page edge",
                ))
        for under, over, share in _collisions(words):
            report.defects.append(Defect(
                kind="collision", page=index, text=under.text, box=_box(under),
                detail=f"{share:.0%} of it is under {over.text!r}",
            ))
    return report


def _short(text: str, limit: int = 32) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def render_text(report: GeometryReport) -> str:
    name = Path(report.path).name
    lines = [f"PDF geometry — {name}"]
    if report.error:
        lines.append(f"  ERROR: {report.error}")
        return "\n".join(lines)
    lines.append(f"  pages       {report.pages}")
    lines.append(f"  words       {report.words}")
    for index, (box, size) in enumerate(zip(report.ink, report.page_sizes, strict=True), 1):
        if box is None:
            lines.append(f"  page {index}     no text ({size[0]:.2f} x {size[1]:.2f}pt)")
        else:
            lines.append(
                f"  page {index}     ink {box[0]:.1f},{box[1]:.1f} - {box[2]:.1f},{box[3]:.1f}"
                f" of {size[0]:.2f} x {size[1]:.2f}pt"
            )
    if report.defects:
        lines.append("")
        lines.append(f"  ERROR: {len(report.defects)} geometry defect(s)")
        for defect in report.defects[:LISTED_DEFECTS]:
            lines.append(
                f"    p{defect.page} {defect.kind:<14} {_short(defect.text)!r} {defect.detail}"
            )
        rest = len(report.defects) - LISTED_DEFECTS
        if rest > 0:
            lines.append(f"    ... and {rest} more")
    else:
        lines.append("")
        lines.append(f"OK: {name}: no text off the page, no text under text")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("pdfs", nargs="+", type=Path, help="built PDFs to measure")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)

    reports = []
    for pdf in args.pdfs:
        if not pdf.is_file():
            print(f"ERROR: {pdf}: file not found")
            return 2
        reports.append(measure(pdf))

    if args.format == "json":
        print(json.dumps([report.to_json() for report in reports], indent=2, ensure_ascii=False))
    else:
        print("\n\n".join(render_text(report) for report in reports))
    return 0 if all(report.ok for report in reports) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
