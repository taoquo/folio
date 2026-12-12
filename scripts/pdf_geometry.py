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

Poppler clips that output to the page box and drops a word that lies entirely
outside it, so the gate reads the page twice: once as it ships, for the page
sizes, and once from a copy whose page boxes reach past every edge. Without
the second reading a column of a table too wide for the paper is not measured
at all -- it is simply absent, and the page is reported clean.

A page that puts text on the paper and yields no word is not a page without
text but a page this gate could not read, and it is refused rather than passed.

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
from dataclasses import dataclass, field, replace
from pathlib import Path
from tempfile import TemporaryDirectory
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

# How far past the page the measurement still looks, in page lengths. The
# widened copy is what makes a word that left the page entirely visible, and
# four page lengths is far beyond any overhang a layout produces; text further
# away than that is not measured.
PAGE_REACH = 4.0

# Poppler cuts a word that crosses the page edge at a glyph boundary, so a word
# at an edge reads differently with the clip moved. A word this close to an
# edge is one Poppler may have cut, so it is not required to appear whole in
# the clipped reading when the two are compared.
EDGE_BAND = 1.0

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


def _rotation(page: Any) -> int:
    """The page's `/Rotate`, including one inherited from a parent node."""
    node = page
    for _ in range(32):  # a page tree is a few levels deep; a cycle is not a tree
        value = node.get("/Rotate")
        if value is not None:
            return int(value.get_object()) % 360
        parent = node.get("/Parent")
        if parent is None:
            break
        node = parent.get_object()
    return 0


def _page_box(page: Any) -> Box:
    """The box Poppler clips to: the crop box, or the media box, and their overlap."""
    left, bottom, right, top = (float(value) for value in page.cropbox)
    media_left, media_bottom, media_right, media_top = (float(value) for value in page.mediabox)
    box = (
        max(left, media_left), max(bottom, media_bottom),
        min(right, media_right), min(top, media_top),
    )
    if box[2] <= box[0] or box[3] <= box[1]:
        raise ValueError("the page box has no area")
    return box


def _unclipped(
    pdf: Path,
) -> tuple[list[list[Word]], list[tuple[float, float]], list[tuple[float, float]]]:
    """Every word on every page in display coordinates, with the page sizes.

    Poppler drops a word that lies entirely outside the page box, so a
    measurement of the page as it ships never sees the text that left the page
    furthest: a column of a table too wide for the paper is simply absent. A
    copy of the PDF whose page boxes reach past every edge keeps those words.

    The box grows on all four sides, which moves the corner Poppler measures
    from by the reach on each axis; every word is moved back by it, so the
    words that were inside the page keep the coordinates they had. Poppler
    reports a page's unrotated size and its words in the turned frame, so the
    size the words are measured against is the box with its axes swapped when
    the page is turned a quarter.

    Returns the words, the size of each page as displayed, and the size of
    each page box as Poppler reports it.
    """
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import RectangleObject

    reader = PdfReader(str(pdf))
    source = list(reader.pages)
    boxes = [_page_box(page) for page in source]
    # One reach for the whole file: it is subtracted from every word, so it
    # has to be the same on every page.
    reach = max(max(right - left, top - bottom) for left, bottom, right, top in boxes) * PAGE_REACH

    writer = PdfWriter()
    sizes: list[tuple[float, float]] = []
    for page, (left, bottom, right, top) in zip(source, boxes, strict=True):
        rotation = _rotation(page)
        if rotation not in (0, 90, 180, 270):
            raise ValueError(f"page rotation {rotation} is not a right angle")
        # Poppler reads the crop box clipped to the media box, so both grow.
        widened = RectangleObject((left - reach, bottom - reach, right + reach, top + reach))
        page.mediabox = widened
        page.cropbox = widened
        writer.add_page(page)
        width, height = right - left, top - bottom
        sizes.append((height, width) if rotation in (90, 270) else (width, height))

    with TemporaryDirectory() as raw:
        copy = Path(raw) / "widened.pdf"
        with copy.open("wb") as handle:
            writer.write(handle)
        pages, _ = words_by_page(copy)
    return [
        [
            replace(
                word,
                x_min=word.x_min - reach, y_min=word.y_min - reach,
                x_max=word.x_max - reach, y_max=word.y_max - reach,
            )
            for word in words
        ]
        for words in pages
    ], sizes, [(right - left, top - bottom) for left, bottom, right, top in boxes]


def _clear_of_edges(word: Word, width: float, height: float) -> bool:
    return (
        word.x_min > EDGE_BAND and word.y_min > EDGE_BAND
        and word.x_max < width - EDGE_BAND and word.y_max < height - EDGE_BAND
    )


# Poppler prints a box to 0.01 pt and a coordinate that lands on a rounding
# boundary can print a hundredth either way, so two readings of one word are
# the same place when they agree to within this.
SAME_PLACE = 0.02


def _same_place(first: Word, second: Word) -> bool:
    return (
        abs(first.x_min - second.x_min) <= SAME_PLACE
        and abs(first.y_min - second.y_min) <= SAME_PLACE
        and abs(first.x_max - second.x_max) <= SAME_PLACE
        and abs(first.y_max - second.y_max) <= SAME_PLACE
    )


def _is_part_of(part: Word, whole: Word) -> bool:
    """Whether `part` is a word Poppler cut from `whole`, or read `whole` as two."""
    return (
        (whole.text.startswith(part.text) or whole.text.endswith(part.text))
        and whole.x_min - SAME_PLACE <= part.x_min and part.x_max <= whole.x_max + SAME_PLACE
        and whole.y_min - SAME_PLACE <= part.y_min and part.y_max <= whole.y_max + SAME_PLACE
    )


def _by_text(words: list[Word]) -> dict[str, list[Word]]:
    grouped: dict[str, list[Word]] = {}
    for word in words:
        grouped.setdefault(word.text, []).append(word)
    return grouped


def _agrees(clipped: list[Word], widened: list[Word], width: float, height: float) -> bool:
    """Whether the clipped reading is the widened one with the page edges cut out.

    Poppler cuts a word that crosses an edge at a glyph boundary, and it can
    read one word as two, so the readings may differ in how the text is cut
    into words. What they may not differ in is the text or where it is: every
    word of one reading has to be a word of the other, or a piece of one, in
    the same place.
    """
    whole = _by_text(widened)
    for word in clipped:
        if any(_same_place(word, other) for other in whole.get(word.text, ())):
            continue
        if not any(_is_part_of(word, other) for other in widened):
            return False
    seen = _by_text(clipped)
    for word in widened:
        if not _clear_of_edges(word, width, height):
            continue
        if any(_same_place(word, other) for other in seen.get(word.text, ())):
            continue
        if not any(_is_part_of(other, word) for other in clipped):
            return False
    return True


def _same_size(first: tuple[float, float], second: tuple[float, float]) -> bool:
    return all(abs(a - b) <= 0.01 for a, b in zip(first, second, strict=True))


def _has_text(value: Any) -> bool:
    if isinstance(value, (bytes, bytearray)):
        return bool(bytes(value).strip())
    return isinstance(value, str) and bool(value.strip())


def _shows_text(operations: Any) -> bool:
    """Whether parsed content-stream operations put any text on the page.

    A string that happens to contain the letters of an operator is not one, so
    the operations are read as the parser cut them rather than searched.
    """
    for operands, operator in operations:
        if operator == b"Tj" and operands and _has_text(operands[0]):
            return True
        if operator == b"TJ" and operands:
            # An array of strings with the kerning between them.
            if any(_has_text(part) for part in operands[0] if not isinstance(part, (int, float))):
                return True
        if operator in (b"'", b'"') and operands and _has_text(operands[-1]):
            return True
    return False


def _forms_show_text(owner: Any, reader: Any, depth: int, seen: set[int]) -> bool:
    from pypdf.generic import ContentStream

    if depth >= 8:  # forms may nest, and a cycle is not a tree
        return False
    resources = owner.get("/Resources")
    xobjects = resources.get("/XObject") if resources is not None else None
    for reference in (xobjects or {}).values():
        form = reference.get_object() if hasattr(reference, "get_object") else reference
        if form.get("/Subtype") != "/Form" or id(form) in seen:
            continue
        seen.add(id(form))
        if _shows_text(ContentStream(form, reader).operations):
            return True
        if _forms_show_text(form, reader, depth + 1, seen):
            return True
    return False


def _page_shows_text(page: Any, reader: Any) -> bool:
    """Whether a page puts text on the paper, read from its content streams.

    Poppler reads its words from the same streams, so this is what the page
    was given to read. Text drawn through a form counts, because a page may
    put all of its text in one.
    """
    stream = page.get_contents()
    if stream is not None and _shows_text(stream.operations):
        return True
    return _forms_show_text(page, reader, 0, set())


def _shows_text_by_page(pdf: Path) -> list[bool]:
    from pypdf import PdfReader

    reader = PdfReader(str(pdf))
    return [_page_shows_text(page, reader) for page in reader.pages]


def measure(pdf: Path) -> GeometryReport:
    """Measure one built PDF. A PDF that cannot be read does not pass."""
    report = GeometryReport(path=str(pdf))
    try:
        clipped, reported = words_by_page(pdf)
        pages, sizes, boxes = _unclipped(pdf)
    except Exception as exc:  # noqa: BLE001 - any failure to read is a failed gate
        report.error = f"{type(exc).__name__}: {exc}"
        return report
    if not (len(pages) == len(sizes) == len(boxes) == len(clipped) == len(reported)):
        report.error = "the widened copy does not have the same pages"
        return report

    shows: list[bool] | None = None
    for index, (inside, words, (width, height), box, seen) in enumerate(
        zip(clipped, pages, sizes, boxes, reported, strict=True), 1
    ):
        report.pages += 1
        if width <= 0 or height <= 0:
            report.error = f"page {index} has no measurable size"
            return report
        # The widened copy has to be the same page with its clip moved: the
        # same box, and the same words in the same places. If it read anything
        # else, the measurement would be of something other than this PDF, and
        # a gate that cannot read its own artifact has no verdict to give.
        if not _same_size(box, seen) or not _agrees(inside, words, width, height):
            report.error = f"page {index}: the widened copy does not read the same page"
            return report

        report.words += len(words)
        report.page_sizes.append((width, height))
        if not words:
            # A page that puts text on the paper and yields no word is a page
            # the gate could not read, not a page without text. A reader that
            # answers with nothing would otherwise make every page clean.
            if shows is None:
                shows = _shows_text_by_page(pdf)
            if shows[index - 1]:
                report.error = f"page {index}: text is drawn on it but no word was read from it"
                return report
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
        # Text that is wholly off the page is clipped away and covers nothing
        # a reader sees, so it is reported as overflow and not as a collision.
        # Its overlap with a word on the page is not text under text.
        on_page = [
            word for word in words
            if word.x_max > 0 and word.y_max > 0 and word.x_min < width and word.y_min < height
        ]
        for under, over, share in _collisions(on_page):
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
