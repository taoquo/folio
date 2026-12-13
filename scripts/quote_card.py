#!/usr/bin/env python3
"""Quote cards: compile one classic line into a share card.

The type is named the way the other layouts are named -- `one-pager`,
`changelog`, `quote-card` / 引语卡 -- and it owns one page per case file
instead of A4. A case picks how its line is read with `writing`: `vertical`
(Chinese set in columns from the right edge, the default) or `horizontal`
(one left-aligned block, which is also the only setting Latin has). The page
stays 1080x1350 either way; only the direction the type runs changes, and
every rule (type fit, seal corner, page gate) is derived from the same
geometry table.

Why this path does not use WeasyPrint
-------------------------------------
The ink layer needs three things the paged-media adapter does not do. Measured
on the WeasyPrint 68 this repository pins:

    writing-mode: vertical-rl        the line sets horizontally
    filter="url(#...feTurbulence)"   the filter is dropped
    mix-blend-mode                   the blend is dropped

So a card is compiled through Chromium's print path -- the browser the Web
tier already depends on -- and the PDF it writes keeps its text as text. The
ink is vector art, the type is real text, and both survive in the artifact.

The seal is a constraint, not a decoration
------------------------------------------
Every card carries a vermilion seal in the corner its line ends in: the lower
left for Chinese columns, which are read from the right, and the lower right for
a block, which is read from the left. It is not a variant: `render_html()`
appends it unconditionally, `Geometry.seal_box` is the only place its geometry
is written, and `check()` fails a card whose measured box leaves that corner or
falls under `MIN_SEAL_PX`. A card without the seal is a build error.

    .venv-weasy/bin/python scripts/quote_card.py \
        --case references/fixtures/quote/qianmen-liushui
    .venv-weasy/bin/python scripts/quote_card.py \
        --case references/fixtures/quote/chunjiang-chaoshui
    .venv-weasy/bin/python scripts/quote_card.py \
        --case references/fixtures/quote/true-places
    .venv-weasy/bin/python scripts/quote_card.py \
        --check dist/quote/qianmen-liushui
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "references" / "fixtures" / "quote"
# The cards a site reads: tracked, so a reader can open one without building.
PUBLISHED = ROOT / "assets" / "quote"
DIST = ROOT / "dist" / "quote"

# The seal contract. It lives here once; the renderer, the manifest and the
# checker all read the same numbers.
SEAL_SIZE = 84
SEAL_INSET = 96
MIN_SEAL_PX = 64
# A Latin seal sets the card's name in tracked capitals inside the mark. These
# are its margin, its tracking, the largest size it will take (so a three-letter
# name does not fill the square) and the smallest size that still reads as type.
SEAL_PAD = 13
SEAL_LATIN_TRACKING = 0.12
SEAL_LATIN_MAX = 22
SEAL_LATIN_MIN = 8


@dataclass(frozen=True)
class Geometry:
    """One writing mode on the card's one page: where the type may sit.

    The page never changes (1080x1350). What changes is the direction the line
    is read in, and with it the box the type may occupy: a vertical card sets
    columns from the right edge down, a horizontal card hangs one left-aligned
    block from the top of its area, so the air falls under the line where the
    ink is, instead of above it.
    """

    writing: str
    width: int
    height: int
    quote_left: int
    quote_right: int
    quote_top: int
    quote_bottom: int
    quote_max_size: int
    source_inset: int
    source_bottom: int
    seal_side: str

    @property
    def seal_box(self) -> tuple[int, int, int, int]:
        """The corner the line ends in: left for columns, right for a block."""
        x = SEAL_INSET if self.seal_side == "left" else self.width - SEAL_INSET - SEAL_SIZE
        return (x, self.height - SEAL_INSET - SEAL_SIZE, SEAL_SIZE, SEAL_SIZE)

    @property
    def source_box(self) -> tuple[str, int, int]:
        """The source line takes the corner the seal leaves free.

        Returned as (edge, inset from that edge, distance from the bottom), and
        the line is set to that edge, so the text grows away from the seal
        rather than towards it.
        """
        edge = "right" if self.seal_side == "left" else "left"
        return (edge, self.source_inset, self.source_bottom)

    @property
    def type_area(self) -> tuple[int, int, int, int]:
        """The box the line may occupy: x, y, width, height."""
        return (self.quote_left, self.quote_top,
                self.width - self.quote_left - self.quote_right,
                self.quote_bottom - self.quote_top)


# Vertical is the type's default: Chinese set in columns from the right edge.
# Horizontal is the same page read the other way -- one left-aligned block,
# which is also what an English line needs, since Latin has no column setting.
# The seal closes the corner the line ends in, and the source names the author
# from the other one, so the two marks balance each other across the page.
VERTICAL = Geometry("vertical", 1080, 1350, 0, 140, 176, 946, 96, 104, 148, "left")
# The horizontal area starts lower than the vertical one on purpose: the block
# hangs from 240, so the empty paper sits between the line and the ink rather
# than above the line, which is what a centred or bottom-set block leaves.
# `quote_max_size` is the page's absolute bound; each language's own ceiling is
# in HORIZONTAL_METRICS and is always the smaller of the two.
HORIZONTAL = Geometry("horizontal", 1080, 1350, 104, 140, 240, 860, 104, 104, 148, "right")
WRITINGS = {g.writing: g for g in (VERTICAL, HORIZONTAL)}

# The vertical names stay module-level: they are the type's default page and
# the numbers the docs quote.
CARD_W, CARD_H = VERTICAL.width, VERTICAL.height
SEAL_BOX = VERTICAL.seal_box
QUOTE_RIGHT, QUOTE_TOP, QUOTE_BOTTOM = VERTICAL.quote_right, VERTICAL.quote_top, VERTICAL.quote_bottom
QUOTE_MAX_SIZE = VERTICAL.quote_max_size
SOURCE_INSET, SOURCE_BOTTOM = VERTICAL.source_inset, VERTICAL.source_bottom

FONT_DIR = ROOT / "assets" / "fonts"
# The card's own two faces. Chinese is set in a Ming face -- a printed Mincho,
# not the brush script the documents use -- and Latin in an old-style that
# shares its pen: at display size both show the modulation between a thick
# stroke and a hairline, which is what the page is doing with its ink. Cormorant
# is the closest Latin revival to that pen: a Garamond cut from calligraphy,
# with the same abrupt transition into a hairline that a Ming has. The Kai stays
# behind the Mincho as a fallback for characters it does not cover.
MINCHO = "Huiwen Mincho"
MINCHO_FILE = FONT_DIR / "HuiwenMincho-Regular.ttf"
KAI = "LXGW WenKai"
KAI_FILES = (
    FONT_DIR / "LXGWWenKai-Regular.ttf",
    FONT_DIR / "LXGWWenKai-Medium.ttf",
)
SERIF = "Cormorant Garamond"
SERIF_FILE = FONT_DIR / "CormorantGaramond-Variable.ttf"
# The face is variable, so the card picks the axis rather than a static file.
# 550 is where its stems carry the ink the Mincho has at these sizes; at its own
# light end the hairlines thin out and the Latin reads paler than the Chinese,
# and past 600 it turns into a poster. The descriptor has to declare the range,
# or the browser synthesises a weight instead of interpolating one.
SERIF_WEIGHTS = (300, 700)
SERIF_WEIGHT = 550

# Vertical columns are tracked airily; a horizontal line is tracked and led to
# the language: Chinese wants air between its characters and loose lines, Latin
# at display size wants its letters tight and its lines close. The Latin leading
# is measured from the face, not from its em: Cormorant's ascender and descender
# leave most of a 1.3 line empty at display size, so a tighter figure reads as a
# block rather than as separate lines.
#
# `max` is the ceiling for that language. A vertical card sets one character per
# column, so 96 px is a column; a horizontal card sets a block, and a block at
# 150 px is a poster, not a page: the reader should find the line, not be told
# it. `measure` is the Latin column as a fraction of the type area: a line set
# across the whole area has no air at either end and wraps wherever it happens
# to end, while a narrower column sets like a book page.
QUOTE_TRACKING = 0.12
HORIZONTAL_METRICS = {
    "zh": {"tracking": 0.04, "leading": 1.45, "max": 84, "measure": 1.0},
    "en": {"tracking": -0.01, "leading": 1.18, "max": 104, "measure": 0.765},
}

# Where the paper stops being paper: every ink composition leaves the lower
# third to the picture, and the source line and seal sit under this line. A
# horizontal block is centred on the paper above it, so the air falls between
# the line and the ink rather than above the line.
HORIZONTAL_HORIZON = 900

# The web copy of a card. The paper's grain is noise, and no lossless codec
# likes noise: one card at print scale costs several megabytes. A page draws a
# card about 380 px wide, so publication carries 720 px -- twice the drawn
# width -- as WebP rather than as the PNG.
WEB_PREVIEW_WIDTH = 720
WEB_PREVIEW_QUALITY = 84

# Colour: the theme profile is the source, these are only the fallbacks that
# keep a card renderable when the profile layer is absent.
# Pigments. A card is a painting, so its mineral colours and its seal are fixed
# while the paper and the ink black follow the scheme. A seal is ink on paper,
# not a UI accent: it stays cinnabar under every theme.
QING = "#4B6570"
SEAL_PIGMENT = "#B83D2E"

FALLBACK = {
    "--color-surface-page": "#F6F0EA",
    "--color-surface-card": "#FBF7F3",
    "--color-text-primary": "#191514",
    "--color-text-secondary": "#5A4A43",
    "--color-text-muted": "#756A63",
}


def _rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _hex(rgb: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c))):02X}" for c in rgb)


def mix(a: str, b: str, t: float) -> str:
    """Mix two hex colours; t=1 returns `b`."""
    ca, cb = _rgb(a), _rgb(b)
    return _hex(tuple(ca[i] + (cb[i] - ca[i]) * t for i in range(3)))


def _projected(theme: str | None) -> dict[str, str]:
    try:
        import projection
    except Exception:  # pragma: no cover - host layout without the profile layer
        return {}
    try:
        return projection.style_projection(None, None, theme).projected
    except Exception:  # pragma: no cover - a broken profile must not stop a card
        return {}


def palette(theme: str | None = None) -> dict[str, str]:
    """Resolve the card's pigments from the theme profile.

    The ink ramp is derived, not listed: five tones between the theme's text
    colour and its paper, so changing the scheme moves the washes too.
    """
    projected = {k: v for k, v in _projected(theme).items() if k in FALLBACK}
    value = {**FALLBACK, **projected}
    paper = value["--color-surface-page"]
    card = value["--color-surface-card"]
    ink = value["--color-text-primary"]
    return {
        "paper": paper,
        "card": card,
        "ink1": ink,
        "ink2": mix(ink, paper, 0.18),
        "ink3": mix(ink, paper, 0.38),
        "ink4": mix(ink, paper, 0.60),
        "ink5": mix(ink, paper, 0.80),
        "seal": SEAL_PIGMENT,
        "qing": QING,
    }


# ---------------------------------------------------------------- the line


def geometry_for(case: dict) -> Geometry:
    """The case's writing mode; unset means the type's default, vertical."""
    name = str(case.get("writing") or VERTICAL.writing).strip()
    if name not in WRITINGS:
        raise ValueError(f"unknown writing mode: {name} (known: {', '.join(WRITINGS)})")
    return WRITINGS[name]


def _is_cjk(ch: str) -> bool:
    return "㐀" <= ch <= "鿿" or "豈" <= ch <= "﫿"


def language_of(text: str) -> str:
    """`zh` or `en`, decided by the line itself, not by a field.

    A line is Chinese when at least a third of its characters are; anything
    else is set as Latin. The language picks the face, the tracking and the
    line height, so a case file cannot claim one and read as the other.
    """
    letters = [ch for ch in text if not ch.isspace()]
    if not letters:
        return "en"
    cjk = sum(1 for ch in letters if _is_cjk(ch))
    return "zh" if cjk * 3 >= len(letters) else "en"


def split_columns(quote: str, max_chars: int = 8) -> list[str]:
    """Break the line at its punctuation, then keep every column readable.

    `门前流水自潺潺，急也向前，缓也向前。` becomes three columns. A clause
    longer than `max_chars` is split without losing a character.
    """
    clauses = re.findall(r"[^，。；、！？：]+[，。；、！？：]?", quote.strip())
    columns: list[str] = []
    for clause in clauses:
        while len(clause) > max_chars:
            columns.append(clause[:max_chars])
            clause = clause[max_chars:]
        if clause:
            columns.append(clause)
    if not columns:
        columns = [quote.strip()]
    return columns


def quote_type(columns: list[str], geo: Geometry = VERTICAL) -> tuple[int, int]:
    """Return (font size, column step) that keep the line inside its box.

    Height sets the size first: the longest column must fit between the quote's
    top and bottom. Width then caps it, so a line with many short clauses steps
    down instead of running off the left edge.
    """
    longest = max(len(c) for c in columns)
    available = geo.quote_bottom - geo.quote_top
    size = min(geo.quote_max_size, available / (longest * (1 + QUOTE_TRACKING)))
    width_room = geo.width - geo.quote_right - 120
    size = min(size, width_room / (len(columns) * (1 + QUOTE_TRACKING + 0.30)))
    size = max(32, round(size))
    step = round(size * (1 + QUOTE_TRACKING + 0.30))
    return size, step


def _is_cjk_punct(ch: str) -> bool:
    """Full-width punctuation: a whole em, not a half one."""
    return "　" <= ch <= "〿" or "！" <= ch <= "｠"


def _advance(ch: str) -> float:
    """A rough em advance for one character: enough to choose a size."""
    if _is_cjk(ch) or _is_cjk_punct(ch):
        return 1.0
    if ch in "iljItf.,;:'’!|()":
        return 0.30
    if ch in "mwMW—–":
        return 0.88
    if ch.isupper():
        return 0.68
    if ch.isspace():
        return 0.28
    return 0.52


def horizontal_lines(quote: str) -> list[str]:
    """How a horizontal card breaks its line.

    Chinese breaks at the punctuation, the way the vertical card breaks at it
    between columns: a couplet keeps one clause to a line, never a line through
    the middle of one. Latin breaks at the same marks for the same reason: the
    clause is what a reader holds, and a column that wraps wherever the measure
    runs out can cut a phrase in half ("true / places never are"). Each clause
    then wraps at its own spaces, which is what the browser is good at.
    """
    text = quote.strip()
    if language_of(text) == "en":
        return _clauses(text)
    return split_columns(text)


# A Latin clause ends at its own punctuation. The marks are the same ones the
# Chinese line breaks at, so the two scripts break at the same rhythm.
_CLAUSE_MARKS = ";:.!?"


def _clauses(text: str) -> list[str]:
    out: list[str] = []
    start = 0
    for i, ch in enumerate(text):
        if ch in _CLAUSE_MARKS:
            piece = text[start:i + 1].strip()
            if piece:
                out.append(piece)
            start = i + 1
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


def quote_type_horizontal(lines: list[str], language: str,
                          geo: Geometry = HORIZONTAL) -> int:
    """The first pass over the card: the size the estimate believes fits.

    The estimate sets the HTML the build opens first; it is deliberately not
    the last word, because a heuristic that comes in low would leave the card
    set smaller than it fits. The browser then searches down from the ceiling
    and the build prints the size it settles on. Word wrapping wastes more of a
    Latin line than of a Chinese one, so the two fill factors differ.
    """
    metrics = HORIZONTAL_METRICS[language]
    tracking, leading = metrics["tracking"], metrics["leading"]
    width, height = geo.type_area[2], geo.type_area[3]
    measure = width * metrics["measure"]
    ceiling = quote_ceiling(language, geo)
    fill = 0.97 if language == "zh" else 0.9
    if language == "zh":
        widest = max(sum(_advance(ch) for ch in line) for line in lines)
        by_width = measure * fill / (widest * (1 + tracking))
        by_height = height / (len(lines) * leading)
        return max(32, min(ceiling, int(min(by_width, by_height))))
    # Each clause wraps on its own, so the block is as tall as the clauses
    # together, not as tall as one continuous run of text.
    advances = [sum(_advance(ch) for ch in line) for line in lines]
    for size in range(ceiling, 31, -1):
        count = sum(max(1, math.ceil(a * size * (1 + tracking) / (measure * fill)))
                    for a in advances)
        if count * size * leading <= height:
            return size
    return 32


def quote_ceiling(language: str, geo: Geometry = HORIZONTAL) -> int:
    """The largest size the page and the language will take, whichever is less."""
    return min(geo.quote_max_size, HORIZONTAL_METRICS[language]["max"])


def optical_top(height: float, geo: Geometry = HORIZONTAL) -> int:
    """Where a horizontal block of this height sits on the page.

    Not the middle of its area, and not the top of it: a two-line couplet hung
    from 240 leaves a void under the line where the picture should breathe, and
    one centred in the area sits low enough to press the card down. The block is
    centred on the paper above the ink instead -- the horizon is where the ink
    compositions begin -- and never rises above the area's top, so a tall Latin
    block is top-aligned and a short couplet floats to its optical place.
    """
    top = round((HORIZONTAL_HORIZON - height) / 2)
    return int(min(max(top, geo.quote_top), geo.quote_bottom - height))


def quote_present(html: str, quote: str, geo: Geometry = VERTICAL) -> bool:
    """Whether the line survives into the page.

    A card breaks its line into columns or into lines, so searching for the
    whole string would fail on a correct card: the pieces are separate runs and
    the punctuation sits in the preceding one. Each piece has to be there
    instead, and nothing else does: a card that dropped a clause fails.
    """
    if geo.writing == "horizontal":
        return all(escape(line) in html for line in horizontal_lines(quote))
    return all(escape(column) in html for column in split_columns(quote))


def seal_lines(case: dict) -> tuple[str, ...]:
    """What the seal engraves: two characters, or the words of a Latin name.

    A Chinese line ends in its own characters: the case may name them, and
    otherwise the line gives its last two. A Latin line has none to give, and a
    single translated word would read as a logo, so its seal carries the card's
    own name in type -- `seal:` if the case names it, else `title` -- split over
    two lines the way two characters stack. The mark stays type in the reader's
    own script either way; that is what keeps it a seal rather than an emblem.
    """
    given = str(case.get("seal") or "").strip()
    bare = [ch for ch in re.sub(r"[，。；、！？：\s]", "", str(case["quote"])) if _is_cjk(ch)]
    if given and _is_cjk(given):
        if not bare:
            raise ValueError("a Latin card's seal sets in Latin type; name it in "
                             "the card's own script, not in characters")
        return tuple(given[:2])
    if given:
        return _seal_words(given)
    if len(bare) >= 2:
        return tuple(bare[-2:])
    words = str(case.get("title") or "").strip()
    if not words:
        raise ValueError("a Latin line needs a `title` or `seal:` for its seal")
    return _seal_words(words)


def _seal_words(name: str) -> tuple[str, ...]:
    """A name set over one or two lines, split where the mark can set it largest.

    The break is chosen by the size it yields, not by how even the halves look:
    the longest line sets the size, so the even split can be the smaller one
    ("Song of / Myself" sets larger than "Song / of Myself"). Even halves break
    a tie, which is the hand a person would choose.
    """
    words = name.split()
    if len(words) <= 2:
        return tuple(words)

    def fit(i: int) -> tuple[float, int]:
        left, right = " ".join(words[:i]), " ".join(words[i:])
        longest = max(len(left), len(right))
        advance = 0.62 * longest + SEAL_LATIN_TRACKING * (longest - 1)
        return (min(SEAL_LATIN_MAX, int((SEAL_SIZE - 2 * SEAL_PAD) / advance)),
                -abs(len(left) - len(right)))

    cut = max(range(1, len(words)), key=fit)
    return (" ".join(words[:cut]), " ".join(words[cut:]))


def seal_text(case: dict) -> str:
    """The seal's content as one string, for the manifest and the gate."""
    lines = seal_lines(case)
    return "".join(lines) if _is_cjk(lines[0]) else " ".join(lines)


# ---------------------------------------------------------------- paper


@lru_cache(maxsize=4)
def _grain_tile(size: int = 256, seed: int = 8) -> str:
    """A seamless dark speckle tile, as a PNG data URI.

    Drawn once and repeated. The earlier version rendered the grain as an SVG
    turbulence filter over the whole page, and Chromium rasterized that region
    at 300 dpi: a 30 MB PDF for one card. A 256 px tile repeats without a seam
    because the noise has no low-frequency component, and it costs about 100 KB.
    """
    try:
        import base64
        import io
        import random

        from PIL import Image
    except Exception:  # pragma: no cover - the paper renders without grain
        return ""
    rng = random.Random(seed)
    alpha = bytes(max(0, min(52, int((200 - max(0, min(255, int(rng.gauss(128, 44))))) * 0.5)))
                  for _ in range(size * size))
    tile = Image.new("RGBA", (size, size), (60, 52, 44, 0))
    tile.putalpha(Image.frombytes("L", (size, size), alpha))
    buffer = io.BytesIO()
    tile.save(buffer, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def grain() -> str:
    tile = _grain_tile()
    if not tile:
        return ""
    return f'<div class="grain" style="background-image:url({tile})"></div>'


# ---------------------------------------------------------------- the art


def _stone(cx: float, cy: float, rx: float, ry: float, rng: random.Random) -> str:
    """A small irregular pebble, not an ellipse.

    Six control points with a little jitter is enough: at this size the eye
    reads the broken edge, not the curve.
    """
    pts = []
    for i in range(9):
        a = 2 * math.pi * i / 9
        k = 1 + rng.uniform(-0.16, 0.12)
        pts.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
    d = f"M {pts[0][0]:.1f} {pts[0][1]:.1f} "
    for i in range(1, len(pts) + 1):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i % len(pts)]
        d += f"Q {(x0 + x1) / 2 + rng.uniform(-1.2, 1.2):.1f} {(y0 + y1) / 2 + rng.uniform(-1.0, 1.0):.1f} {x1:.1f} {y1:.1f} "
    return d + "Z"


def _water_defs(p: dict[str, str]) -> str:
    """The gradients and the edge filter both water compositions share."""
    return (
        '<defs>'
        '<linearGradient id="waterFade" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0" stop-color="{p["qing"]}" stop-opacity="0"/>'
        f'<stop offset=".16" stop-color="{p["qing"]}" stop-opacity=".46"/>'
        f'<stop offset=".84" stop-color="{p["qing"]}" stop-opacity=".40"/>'
        f'<stop offset="1" stop-color="{p["qing"]}" stop-opacity="0"/>'
        "</linearGradient>"
        '<radialGradient id="waterPool" cx=".5" cy=".5" r=".5">'
        f'<stop offset="0" stop-color="{p["qing"]}" stop-opacity=".14"/>'
        f'<stop offset="1" stop-color="{p["qing"]}" stop-opacity="0"/>'
        "</radialGradient>"
        # A light displacement: the line stops being a curve and becomes a
        # stroke. Scale stays low so the water never looks torn.
        '<filter id="waterEdge" x="-4%" y="-4%" width="108%" height="108%">'
        '<feTurbulence type="fractalNoise" baseFrequency="0.028" numOctaves="2" seed="4" result="n"/>'
        '<feDisplacementMap in="SourceGraphic" in2="n" scale="1.6" '
        'xChannelSelector="R" yChannelSelector="G"/>'
        "</filter>"
        "</defs>"
    )


def _water_band(out: list[str], p: dict[str, str], rng: random.Random, *,
                x0_range: tuple[float, float], x1_range: tuple[float, float],
                y0: float, y1: float, step_range: tuple[float, float]) -> None:
    """One band of surface lines, laid down top to bottom.

    Spacing is irregular on purpose -- evenly spaced rules read as ruled paper.
    A few lines are dry (broken), and every third line carries a second, paler
    edge: depth comes from the second stroke, not from pushing one darker. The
    band is the same code in both shapes; only where it starts and how far it
    runs differ.
    """
    y = y0
    index = 0
    while y < y1:
        x0 = rng.uniform(*x0_range)
        x1 = rng.uniform(*x1_range)
        amp = rng.uniform(1.2, 5.4)
        period = rng.uniform(88, 224)
        d = f"M {x0:.1f} {y:.1f} "
        x = x0
        k = 0
        while x < x1:
            nx = min(x + period, x1)
            sway = (amp if k % 2 == 0 else -amp) * rng.uniform(0.55, 1.15)
            d += f"Q {(x + nx) / 2:.1f} {y + sway:.1f} {nx:.1f} {y + rng.uniform(-0.6, 0.6):.1f} "
            x = nx
            k += 1
        weight = rng.uniform(0.38, 1.05)
        dry = rng.random() < 0.28
        opacity = rng.uniform(0.4, 1.0)
        dash = f' stroke-dasharray="{rng.randint(28, 60)} {rng.randint(4, 14)}"' if dry else ""
        if index % 3 == 0:
            # A line under the line: depth comes from the second edge, not from
            # pushing one stroke darker.
            out.append(
                f'<path d="{d}" fill="none" stroke="url(#waterFade)" stroke-width="{weight:.2f}" '
                f'opacity="{opacity * 0.22:.2f}" transform="translate(0 3)"{dash}/>'
            )
        out.append(
            f'<path d="{d}" fill="none" stroke="url(#waterFade)" stroke-width="{weight:.2f}" '
            f'opacity="{opacity:.2f}" stroke-linecap="round"{dash}/>'
        )
        y += rng.uniform(*step_range)
        index += 1


def _water_stone(out: list[str], p: dict[str, str], rng: random.Random,
                 cx: float, cy: float, spread: float = 210,
                 flat: float = 0.235, scale: float = 1.0) -> None:
    """The impact: heavier lines behind it, broken rings, the stone, droplets."""
    for offset, weight, span in ((-26, 1.5, 0.5), (34, 1.15, 0.66)):
        yy = cy + offset * scale
        out.append(
            f'<path d="M {cx - spread * span:.1f} {yy:.1f} Q {cx:.1f} {yy - 7:.1f} '
            f'{cx + spread * span:.1f} {yy:.1f}" fill="none" stroke="{p["qing"]}" '
            f'stroke-width="{weight * scale:.2f}" opacity=".28" stroke-linecap="round"/>'
        )
    for i, r in enumerate([30, 56, 86, 122, 164]):
        out.append(
            f'<ellipse cx="{cx}" cy="{cy}" rx="{r * scale:.1f}" ry="{r * scale * flat:.1f}" fill="none" '
            f'stroke="{p["qing"]}" stroke-width="{(0.85 - i * 0.11) * scale:.2f}" '
            f'opacity="{0.42 - i * 0.075:.2f}" '
            f'stroke-dasharray="{rng.randint(14, 30)} {rng.randint(7, 16)}"/>'
        )
    # The impact itself: a wet ring that closes, then the pebble sitting in it.
    out.append(
        f'<ellipse cx="{cx}" cy="{cy + 2}" rx="{19 * scale:.1f}" ry="{4.6 * scale:.1f}" fill="none" '
        f'stroke="{p["ink3"]}" stroke-width=".8" opacity=".22"/>'
    )
    out.append(f'<path d="{_stone(cx, cy, 13.2 * scale, 5.8 * scale, rng)}" fill="{p["ink1"]}" opacity=".86"/>')
    out.append(f'<path d="{_stone(cx - 3.2 * scale, cy - 2.0 * scale, 4.6 * scale, 2.0 * scale, rng)}" '
               f'fill="{p["ink4"]}" opacity=".5"/>')
    out.append(f'<ellipse cx="{cx - 16 * scale}" cy="{cy + 12 * scale}" rx="{22 * scale:.1f}" '
               f'ry="{2.6 * scale:.1f}" fill="{p["ink3"]}" opacity=".18"/>')
    for dx, dy, r in ((-24, -9, 1.6), (22, -12, 1.2)):
        out.append(f'<circle cx="{cx + dx * scale}" cy="{cy + dy * scale}" r="{r * scale}" '
                   f'fill="{p["ink3"]}" opacity=".4"/>')


def art_water(p: dict[str, str], seed: int = 19) -> str:
    """Water as line, not as fill: varied lines, one dropping stone.

    A wash sits under the impact so the surface has depth without being
    painted, and two heavier lines sit behind the stone: the only place the
    surface is dense.
    """
    rng = random.Random(seed)
    out = [_water_defs(p)]
    cx, cy = 742, 1128
    out.append(f'<ellipse cx="{cx}" cy="{cy + 6}" rx="250" ry="96" fill="url(#waterPool)"/>')
    for yy, xa, xb, op in ((906, 300, 700, 0.16), (922, 420, 880, 0.13)):
        out.append(
            f'<path d="M {xa} {yy} Q {(xa + xb) / 2} {yy - 3} {xb} {yy}" fill="none" '
            f'stroke="url(#waterFade)" stroke-width=".5" opacity="{op}"/>'
        )
    _water_band(out, p, rng, x0_range=(196, 352), x1_range=(760, 968),
                y0=936.0, y1=1330, step_range=(15, 25))
    _water_stone(out, p, rng, cx, cy)
    for x, y0, rx, ry, op in [(452, 900, 5.0, 2.4, 0.30), (528, 932, 3.2, 1.6, 0.24),
                              (612, 1276, 4.2, 1.9, 0.22)]:
        out.append(f'<ellipse cx="{x}" cy="{y0}" rx="{rx}" ry="{ry}" fill="{p["qing"]}" opacity="{op}"/>')
    return (
        f'<svg class="art" viewBox="0 0 {CARD_W} {CARD_H}" aria-hidden="true">'
        f'<g filter="url(#waterEdge)">{"".join(out)}</g></svg>'
    )


# Art is the same whichever way the type runs: a vertical and a horizontal
# card differ in the setting of their line, not in their picture.
ART_KINDS = {"water": art_water}


def art_svg(kind: str, p: dict[str, str], seed: int) -> str:
    draw = ART_KINDS.get(kind)
    if draw is None:
        raise ValueError(f"unknown art kind: {kind} (known: {', '.join(sorted(ART_KINDS))})")
    return draw(p, seed)


# ---------------------------------------------------------------- the seal


def _seal_glyph(lines: tuple[str, ...], size: int) -> int:
    """The size the name sets at, or a refusal when it cannot be read.

    A capital in Cormorant is about .62 em, which is all the accuracy the fit
    needs. The floor is a reading floor, not a fit: below it the mark would hold
    a grey smear rather than type, so a name that cannot hold its size is a case
    error with a way out (name the seal yourself) instead of a quiet defect.
    """
    inner = size - 2 * SEAL_PAD
    longest = max(len(line) for line in lines)
    advance = 0.62 * longest + SEAL_LATIN_TRACKING * (longest - 1)
    glyph = min(SEAL_LATIN_MAX, int(inner / advance))
    if glyph < SEAL_LATIN_MIN:
        text = " ".join(lines)
        raise ValueError(f"the seal {text!r} is too long for the {size} px mark; "
                         "give it a shorter `seal:`")
    return glyph


def _seal_latin(lines: tuple[str, ...], size: int) -> tuple[str, str]:
    """The Latin seal: the card's name set small, tracked, inside the mark.

    The type is sized to the mark rather than the mark to the type, so a long
    name shrinks and never leaves the square. The tracking is corrected by half
    a space so the line sits centred: the browser puts the last letter's
    trailing space inside the anchor.
    """
    glyph = _seal_glyph(lines, size)
    x = size / 2 - glyph * SEAL_LATIN_TRACKING / 2
    if len(lines) == 1:
        ys = [size / 2 + glyph * 0.34]
    else:
        gap = glyph * 1.25
        ys = [size / 2 - gap / 2 + glyph * 0.34, size / 2 + gap / 2 + glyph * 0.34]
    body = "".join(
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{glyph}" '
        f'letter-spacing="{SEAL_LATIN_TRACKING}em">{escape(line.upper())}</text>'
        for line, y in zip(lines, ys))
    return body, " ".join(lines)


def seal_svg(p: dict[str, str], lines: tuple[str, ...], geo: Geometry = VERTICAL) -> str:
    """The mark every card ends with.

    Drawn as vector inside the page, not as a font glyph, so it cannot fall
    back to a substitute face. The displacement filter roughens only the wax
    body; the type stays crisp. Its corner is where the reading ends: a
    right-hand column runs downward and closes at the lower left, a block read
    from the left closes at the lower right, and the source line takes whichever
    corner the seal leaves.

    Two characters fill the square as a carved seal does; a Latin name is set
    in tracked capitals instead, so the mark carries the reader's own type at
    both scripts.
    """
    x, y, size, _ = geo.seal_box
    if _is_cjk(lines[0]):
        text = "".join(lines)
        # Equal margins top and bottom, and a slightly wider gap between the
        # characters than the margin, as a carved seal has.
        glyph = round(size * 0.40)
        body = (f'<text x="{size / 2}" y="{size * 0.44}" font-size="{glyph}">{lines[0]}</text>\n'
                f'  <text x="{size / 2}" y="{size * 0.92}" font-size="{glyph}">{lines[1]}</text>')
        label = f"印章：{text}"
    else:
        body, text = _seal_latin(lines, size)
        label = f"Seal: {text}"
    return f'''<svg class="seal" data-folio-seal="{escape(text)}" width="{size}" height="{size}"
  viewBox="0 0 {size} {size}" style="left:{x}px;top:{y}px"
  role="img" aria-label="{escape(label)}">
  <defs>
    <filter id="sealEdge" x="-14%" y="-14%" width="128%" height="128%">
      <feTurbulence type="fractalNoise" baseFrequency="0.085" numOctaves="2" seed="9" result="n"/>
      <feDisplacementMap in="SourceGraphic" in2="n" scale="2.4" xChannelSelector="R" yChannelSelector="G"/>
    </filter>
    <filter id="sealRule" x="-14%" y="-14%" width="128%" height="128%">
      <feTurbulence type="fractalNoise" baseFrequency="0.13" numOctaves="2" seed="3" result="n"/>
      <feDisplacementMap in="SourceGraphic" in2="n" scale="1.1" xChannelSelector="R" yChannelSelector="G"/>
    </filter>
  </defs>
  <rect data-folio-seal-body width="{size}" height="{size}" rx="3" fill="{p['seal']}" opacity=".94"
        filter="url(#sealEdge)"/>
  <rect x="4" y="4" width="{size - 8}" height="{size - 8}" fill="none"
        stroke="{p['card']}" stroke-width=".9" opacity=".5" filter="url(#sealRule)"/>
  {body}
</svg>'''


def _source_style(geo: Geometry) -> str:
    """Place the source in the corner the seal leaves free.

    A right-hung line takes its own width rather than the width left over to
    its right, and it carries the trailing letter-space of its last character
    inside that width, so it pulls itself back by one space to sit on the
    measure the way a left-hung line does.
    """
    side, inset, bottom = geo.source_box
    shape = "width:max-content;margin-right:-.16em;" if side == "right" else ""
    return f"{side}:{inset}px;bottom:{bottom}px;text-align:{side};{shape}"


# ---------------------------------------------------------------- the card

CSS = """
:root {
  --paper: %(paper)s;
  --card: %(card)s;
  --ink-1: %(ink1)s;
  --ink-2: %(ink2)s;
  --ink-3: %(ink3)s;
  --ink-4: %(ink4)s;
  --ink-5: %(ink5)s;
  --seal: %(seal)s;
  --qing: %(qing)s;
  --mincho: "%(mincho)s";
  --kai: "%(kai)s";
}
/* A descriptor takes the family name literally: var() is not substituted in
   @font-face, and a rule that uses it is dropped without a warning. */
@font-face { font-family: "%(mincho)s"; font-weight: 400; font-style: normal;
  src: url("%(mincho_file)s") format("truetype"); }
@font-face { font-family: "%(kai)s"; font-weight: 400; font-style: normal;
  src: url("%(regular)s") format("truetype"); }
@font-face { font-family: "%(kai)s"; font-weight: 500; font-style: normal;
  src: url("%(medium)s") format("truetype"); }
@page { size: %(w)spx %(h)spx; margin: 0; }
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: %(w)spx; height: %(h)spx; background: var(--paper); }
body { font-family: var(--mincho), var(--kai); -webkit-font-smoothing: antialiased; }
.card { position: relative; width: 100%%; height: 100%%; overflow: hidden; }
.paper {
  position: absolute; inset: 0;
  background:
    radial-gradient(120%% 90%% at 17%% 5%%, rgba(255, 255, 255, .62), transparent 58%%),
    radial-gradient(85%% 70%% at 86%% 94%%, rgba(0, 0, 0, .045), transparent 62%%),
    var(--paper);
}
.grain { position: absolute; inset: 0; background-repeat: repeat; pointer-events: none; }
.art { position: absolute; inset: 0; width: 100%%; height: 100%%; }
.quote { position: absolute; writing-mode: vertical-rl; color: var(--ink-1);
  line-height: 1; }
.quote-h { position: absolute; color: var(--ink-1); }
.source { position: absolute; color: var(--ink-4); font-size: 20px;
  letter-spacing: .16em; }
.seal { position: absolute; overflow: visible; }
.seal text { fill: var(--card); font-family: var(--mincho), var(--kai); text-anchor: middle;
  paint-order: stroke; stroke: var(--card); stroke-width: .7px; }
%(latin)s"""

# Only a Latin card carries this face: on a Chinese card the element would be
# downloaded and never used, and the PDF would grow by half a megabyte. The
# stack puts the Latin face first and the Kai behind it, so a stray Chinese
# character in an English source still sets in the right hand.
LATIN_CSS = f"""@font-face {{ font-family: "{SERIF}"; font-weight: {SERIF_WEIGHTS[0]} {SERIF_WEIGHTS[1]}; font-style: normal;
  src: url("%(serif)s") format("truetype"); }}
body {{ font-family: "{SERIF}", var(--mincho), var(--kai), Georgia, serif;
  font-weight: {SERIF_WEIGHT}; }}
/* A Latin card's seal is set in the Latin face too: the mark carries the
   reader's own script at both ends of the page. */
.seal text {{ font-family: "{SERIF}"; font-weight: 600; }}
"""

PAGE = """<!doctype html>
<html lang="%(lang)s">
<head>
<meta charset="utf-8">
<title>%(title)s · %(label)s · Folio</title>
<meta name="generator" content="Folio">
<style>%(css)s</style>
</head>
<body>
<main class="card">
  <div class="paper"></div>
  %(art)s
  %(quote)s
  <p class="source" style="%(source_style)s">%(source)s</p>
  %(seal)s
  %(grain)s
</main>
</body>
</html>
"""

def render_html(case: dict, theme: str | None = None, fit_size: int | None = None,
                type_top: int | None = None) -> str:
    """One case -> one page. The seal is appended here and nowhere optional.

    `fit_size` is the type size the browser settled on for a horizontal card,
    and `type_top` where the measured block sits; the build renders once,
    measures, and renders again with both, so the stored HTML is the page that
    was printed.
    """
    p = palette(theme)
    geo = geometry_for(case)
    kind = str(case.get("art") or "water")
    quote = str(case["quote"]).strip()
    language = language_of(quote)
    if geo.writing == "vertical":
        columns = split_columns(quote)
        size, step = quote_type(columns, geo)
        blocks = []
        for i, column in enumerate(columns):
            right = geo.quote_right + i * step
            blocks.append(
                f'<div class="quote" style="right:{right}px;top:{geo.quote_top}px;'
                f'font-size:{size}px;letter-spacing:{QUOTE_TRACKING}em">{escape(column)}</div>'
            )
        block = "\n  ".join(blocks)
    else:
        lines = horizontal_lines(quote)
        size = fit_size or quote_type_horizontal(lines, language, geo)
        left, area_top, width, height = geo.type_area
        top = area_top if type_top is None else int(type_top)
        measure = int(width * HORIZONTAL_METRICS[language]["measure"])
        body = "<br>".join(escape(line) for line in lines)
        if language == "en":
            # The clauses are broken here; the words inside each one are the
            # browser's to wrap, balanced so the column has no long and short
            # lines. A Chinese clause never wraps: it is set whole.
            shape = f"width:{measure}px;text-wrap:balance;"
        else:
            shape = "width:max-content;white-space:nowrap;"
        block = (
            f'<div class="quote-h" data-folio-type="{language}"'
            f' data-fit-width="{measure}" data-fit-height="{height}"'
            f' data-fit-max="{quote_ceiling(language, geo)}"'
            f' style="left:{left}px;top:{top}px;{shape}'
            f'font-size:{size}px;line-height:{HORIZONTAL_METRICS[language]["leading"]};'
            f'letter-spacing:{HORIZONTAL_METRICS[language]["tracking"]}em">'
            f"{body}</div>"
        )
    latin = LATIN_CSS % {"serif": SERIF_FILE.as_uri()} if language == "en" else ""
    css = CSS % {
        **p,
        "mincho": MINCHO,
        "mincho_file": MINCHO_FILE.as_uri(),
        "kai": KAI,
        "regular": KAI_FILES[0].as_uri(),
        "medium": KAI_FILES[1].as_uri(),
        "w": geo.width,
        "h": geo.height,
        "latin": latin,
    }
    return PAGE % {
        "title": escape(str(case.get("title") or quote[:12])),
        "label": "Quote Card" if language == "en" else "引语卡",
        "lang": "en" if language == "en" else "zh-Hans",
        "css": css,
        "art": art_svg(kind, p, int(case.get("seed") or 19)),
        "quote": block,
        "source": escape(str(case["source"])),
        "source_style": _source_style(geo),
        "seal": seal_svg(p, seal_lines(case), geo),
        "grain": grain(),
    }


# ---------------------------------------------------------------- the build


def load_case(path: str | Path) -> dict:
    import yaml

    base = Path(path)
    if base.is_dir():
        for name in ("card.yaml", "card.yml", "card.json"):
            if (base / name).is_file():
                base = base / name
                break
    if not base.is_file():
        raise FileNotFoundError(f"no case file at {path}")
    if base.suffix == ".json":
        data = json.loads(base.read_text(encoding="utf-8"))
    else:
        data = yaml.safe_load(base.read_text(encoding="utf-8")) or {}
    for key in ("quote", "source"):
        if not str(data.get(key) or "").strip():
            raise ValueError(f"{base.name}: `{key}` is required")
    writing = str(data.get("writing") or "").strip()
    if writing and writing not in WRITINGS:
        raise ValueError(f"{base.name}: unknown writing {writing!r} "
                         f"(known: {', '.join(WRITINGS)})")
    data["writing"] = writing or VERTICAL.writing
    if data["writing"] == "vertical" and language_of(str(data["quote"])) == "en":
        raise ValueError(f"{base.name}: a Latin line sets horizontally; "
                         "give it `writing: horizontal`")
    try:
        lines = seal_lines(data)
        if not _is_cjk(lines[0]):
            _seal_glyph(lines, SEAL_SIZE)
    except ValueError as exc:
        raise ValueError(f"{base.name}: {exc}") from exc
    data["slug"] = str(data.get("slug") or base.parent.name)
    data["_source"] = str(base)
    return data


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def case_record(case_path: str | Path) -> str:
    """How a manifest names the case it was built from.

    A case in the repository is named by its place in it, so the manifest can
    be checked from any checkout. An absolute path names one machine: a
    published manifest that recorded one passed its gate where it was built
    and failed in every other checkout. A case outside the repository has no
    place in it, so it keeps its absolute path.
    """
    path = Path(case_path)
    resolved = (path if path.is_absolute() else ROOT / path).resolve()
    try:
        return resolved.relative_to(ROOT).as_posix()
    except ValueError:
        return str(resolved)


def _web_preview(png_path: Path, web_path: Path) -> tuple[int, int]:
    """The page at screen width, for the sites that show a card.

    Returns the size it wrote, which the manifest records beside the digest.
    """
    from PIL import Image

    with Image.open(png_path) as page:
        height = round(page.height * WEB_PREVIEW_WIDTH / page.width)
        preview = page.convert("RGB").resize((WEB_PREVIEW_WIDTH, height), Image.LANCZOS)
    preview.save(web_path, "WEBP", quality=WEB_PREVIEW_QUALITY, method=6)
    return WEB_PREVIEW_WIDTH, height


# The two measurements the build takes from the page itself. A horizontal
# block has no fixed height: the browser decides how many lines the measure
# takes, so the build asks for the result rather than predicting it.
_FIT_JS = """() => {
  const el = document.querySelector('.quote-h');
  if (!el) return null;
  const tall = Number(el.dataset.fitHeight);
  const wide = Number(el.dataset.fitWidth);
  const fits = () => {
    const r = el.getBoundingClientRect();
    return r.height <= tall + 0.5 && r.width <= wide + 0.5;
  };
  // Search down from the ceiling, not up from the estimate: the estimate is a
  // heuristic, and a heuristic that comes in low would leave the card set
  // smaller than it fits.
  let size = Number(el.dataset.fitMax) || parseFloat(getComputedStyle(el).fontSize);
  el.style.fontSize = size + 'px';
  while (size > 32 && !fits()) {
    size -= 1;
    el.style.fontSize = size + 'px';
  }
  return size;
}"""

_MEASURE_JS = """() => {
  const box = el => {
    const r = el.getBoundingClientRect();
    return {x: r.x, y: r.y, w: r.width, h: r.height};
  };
  const seal = box(document.querySelector('[data-folio-seal]'));
  const one = document.querySelector('.quote-h');
  if (one) {
    const style = getComputedStyle(one);
    const size = parseFloat(style.fontSize);
    const line = parseFloat(style.lineHeight);
    const r = box(one);
    return {seal, type: r, size, lines: Math.round(r.h / line)};
  }
  const columns = [...document.querySelectorAll('.quote')].map(box);
  const x0 = Math.min(...columns.map(c => c.x));
  const y0 = Math.min(...columns.map(c => c.y));
  const x1 = Math.max(...columns.map(c => c.x + c.w));
  const y1 = Math.max(...columns.map(c => c.y + c.h));
  return {
    seal,
    type: {x: x0, y: y0, w: x1 - x0, h: y1 - y0},
    size: parseFloat(getComputedStyle(document.querySelector('.quote')).fontSize),
    lines: columns.length,
  };
}"""


def require_faces(language: str) -> None:
    """Refuse to render a card in a substitute face.

    The browser falls back without a warning when a face's file is absent, and
    a substitute changes the setting the card was measured in -- the page still
    builds and still looks plausible. The faces ship with the project, so a
    missing file is a broken checkout, not a state to render through.
    """
    needed = [MINCHO_FILE] + ([SERIF_FILE] if language == "en" else [])
    missing = [str(path) for path in needed if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            "quote-card: missing face(s): " + ", ".join(missing)
            + " -- the card faces live in assets/fonts/; restore them before building")


def build(case_path: str | Path, out_root: str | Path | None = None,
          theme: str | None = None, dsf: int = 1) -> Path:
    """Render one case to HTML, PDF, PNG and a manifest."""
    case = load_case(case_path)
    geo = geometry_for(case)
    require_faces(language_of(str(case["quote"])))
    out = Path(out_root) / case["slug"] if out_root else DIST / case["slug"]
    out.mkdir(parents=True, exist_ok=True)
    html_path = out / "card.html"
    html_path.write_text(render_html(case, theme), encoding="utf-8")

    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # pragma: no cover - dependency guidance
        raise RuntimeError(
            "quote-card needs a browser: python -m pip install -r requirements-nightly.txt "
            "&& python -m playwright install chromium"
        ) from exc

    pdf_path, png_path = out / "card.pdf", out / "card.png"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": geo.width, "height": geo.height},
                                device_scale_factor=dsf)
        page.goto(html_path.as_uri())
        page.evaluate("() => document.fonts.ready")
        if geo.writing == "horizontal":
            # Only the browser knows how many lines the measure takes, so it
            # settles the size; and only the settled block knows its height, so
            # the second pass places it. Write both back into the HTML -- the
            # stored page is the printed page -- and reload rather than assume
            # the earlier pass was right. The query string keeps the reload off
            # the cache.
            fit = int(page.evaluate(_FIT_JS))
            html_path.write_text(render_html(case, theme, fit_size=fit), encoding="utf-8")
            page.goto(f"{html_path.as_uri()}?settled={fit}")
            page.evaluate("() => document.fonts.ready")
            top = optical_top(page.evaluate(_MEASURE_JS)["type"]["h"], geo)
            html_path.write_text(render_html(case, theme, fit_size=fit, type_top=top),
                                 encoding="utf-8")
            page.goto(f"{html_path.as_uri()}?settled={fit}&top={top}")
            page.evaluate("() => document.fonts.ready")
            if int(page.evaluate(_FIT_JS)) != fit:
                raise RuntimeError(f"{case['slug']}: the page did not settle at {fit}px")
        seen = page.evaluate(_MEASURE_JS)
        page.pdf(path=str(pdf_path), width=f"{geo.width}px", height=f"{geo.height}px",
                 print_background=True,
                 margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
        page.screenshot(path=str(png_path))
        browser.close()

    p = palette(theme)
    language = language_of(str(case["quote"]))
    web_path = out / "card.webp"
    preview_width, preview_height = _web_preview(png_path, web_path)
    box = [round(seen["seal"][k]) for k in ("x", "y", "w", "h")]
    manifest = {
        "format": "folio.quote-card/1",
        "slug": case["slug"],
        "quote": case["quote"],
        "source": escape(str(case["source"])),
        "art": case.get("art") or "water",
        "writing": geo.writing,
        "language": language,
        "page": {"width": geo.width, "height": geo.height, "scale": dsf,
                 "preview": {"format": "webp", "width": preview_width,
                             "height": preview_height}},
        "type": {"size": seen["size"], "lines": seen["lines"],
                 "line_height": (HORIZONTAL_METRICS[language]["leading"]
                                 if geo.writing == "horizontal" else 1.0),
                 "area": list(geo.type_area),
                 "box": [round(seen["type"][k]) for k in ("x", "y", "w", "h")]},
        "theme": {"name": theme or "default", "paper": p["paper"], "ink": p["ink1"]},
        "seal": {"text": seal_text(case),
                 "mode": "characters" if _is_cjk(seal_text(case)) else "type",
                 "lines": list(seal_lines(case)),
                 "colour": SEAL_PIGMENT,
                 "box": box,
                 "contract": list(geo.seal_box),
                 "min_px": MIN_SEAL_PX},
        "digests": {"html": _digest(html_path), "pdf": _digest(pdf_path),
                    "png": _digest(png_path), "webp": _digest(web_path)},
        "case": case_record(case["_source"]),
        "case_digest": _digest(Path(case["_source"])),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    return out


# ---------------------------------------------------------------- the gate


def check(built_dir: str | Path) -> list[str]:
    """The static gate over a card this machine built. Needs no browser.

    The seal rules are the hard constraint the type carries, so they are the
    first four lines of any failure list.
    """
    out = Path(built_dir)
    manifest_path = out / "manifest.json"
    if not manifest_path.is_file():
        return [f"Q-CARD-01: no manifest at {manifest_path}"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    html_path = out / "card.html"
    html = html_path.read_text(encoding="utf-8") if html_path.is_file() else ""
    return _issues(out, manifest, html)


def check_published(published_dir: str | Path) -> list[str]:
    """The same gate over a tracked card under `assets/quote/`.

    Publication carries the page a reader opens and the image a site draws, not
    the HTML: that file names the faces by absolute file URI, so it is one
    machine's build product rather than an artifact. What stays verifiable
    without a browser is whether the artifacts still match their manifest, and
    whether the manifest still describes the case in this checkout.
    """
    out = Path(published_dir)
    manifest_path = out / "manifest.json"
    if not manifest_path.is_file():
        return [f"Q-CARD-01: no manifest at {manifest_path}"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return _issues(out, manifest, None)


def _issues(out: Path, manifest: dict, html: str | None) -> list[str]:
    """Every rule the manifest can answer, plus the ones only the page can.

    `html` is `None` for a published card, and the rules that read the rendered
    page are then skipped rather than reported as missing.
    """
    issues: list[str] = []

    page = manifest.get("page") or {}
    writing = str(manifest.get("writing") or "")
    geo = WRITINGS.get(writing)
    if geo is None:
        issues.append(f"Q-PAGE-02: writing {writing!r} is not one of "
                      f"{', '.join(WRITINGS)}")
        geo = VERTICAL
    if (page.get("width"), page.get("height")) != (geo.width, geo.height):
        issues.append(f"Q-PAGE-01: page is {page.get('width')}x{page.get('height')}, "
                      f"expected {geo.width}x{geo.height}")
    preview = page.get("preview") or {}
    if not preview:
        issues.append("Q-PAGE-03: the manifest records no web preview")
    else:
        wide, tall = preview.get("width"), preview.get("height")
        expected_tall = round(WEB_PREVIEW_WIDTH * geo.height / geo.width)
        if (wide, tall) != (WEB_PREVIEW_WIDTH, expected_tall):
            issues.append(f"Q-PAGE-03: the web preview is {wide}x{tall}, expected "
                          f"{WEB_PREVIEW_WIDTH}x{expected_tall}")

    seal = manifest.get("seal") or {}
    box = seal.get("box") or []
    if html is not None and 'data-folio-seal' not in html:
        issues.append("Q-SEAL-01: card.html carries no seal element")
    if len(box) != 4:
        issues.append("Q-SEAL-02: manifest records no seal box")
    else:
        x, y, w, h = box
        if w < MIN_SEAL_PX or h < MIN_SEAL_PX:
            issues.append(f"Q-SEAL-02: seal is {w}x{h}px, floor is {MIN_SEAL_PX}px")
        side_gap = x if geo.seal_side == "left" else geo.width - (x + w)
        bottom_gap = geo.height - (y + h)
        if side_gap > SEAL_INSET + 24 or bottom_gap > SEAL_INSET + 24:
            issues.append(
                f"Q-SEAL-03: seal sits {side_gap}px from the {geo.seal_side} and "
                f"{bottom_gap}px from the bottom; it must stay in the corner the "
                f"line ends in"
            )
        if list(box) != list(geo.seal_box):
            issues.append(f"Q-SEAL-04: seal box {box} drifted from the contract {list(geo.seal_box)}")
    if html is not None and SEAL_PIGMENT not in html:
        issues.append(f"Q-SEAL-05: the seal is not drawn in cinnabar ({SEAL_PIGMENT})")

    quote = str(manifest.get("quote") or "")
    if html is not None and quote and not quote_present(html, quote, geo):
        issues.append("Q-TYPE-01: manifest quote is not in the rendered HTML")
    source = str(manifest.get("source") or "")
    if html is not None and source and source not in html:
        issues.append("Q-TYPE-02: manifest source is not in the rendered HTML")
    measured = (manifest.get("type") or {}).get("box") or []
    if len(measured) == 4:
        ax, ay, aw, ah = geo.type_area
        x, y, w, h = measured
        # Two pixels of slack: a line box rounds the font's own ascent and
        # descent, which can put a fitted column a pixel past its bound. A real
        # overflow is a whole character, so the slack cannot hide one.
        if (x < ax - 2 or y < ay - 2 or x + w > ax + aw + 2 or y + h > ay + ah + 2):
            issues.append(f"Q-TYPE-03: the type box {measured} leaves its area "
                          f"{list(geo.type_area)}")
    if manifest.get("language") == "en" and geo.writing != "horizontal":
        issues.append("Q-TYPE-04: a Latin card must set horizontally")
    art = manifest.get("art")
    if art not in ART_KINDS:
        issues.append(f"Q-ART-01: unknown art kind {art!r}")

    # A built card carries all four; a published one carries the page and the
    # image, and its manifest is the record of exactly those.
    required = ("html", "pdf", "png", "webp") if html is not None else ("pdf", "webp")
    digests = manifest.get("digests") or {}
    for kind in required:
        path = out / f"card.{kind}"
        expected = digests.get(kind)
        if not path.is_file():
            issues.append(f"Q-FILE-01: {path.name} is missing")
        elif not expected:
            issues.append(f"Q-FILE-03: the manifest records no digest for {path.name}")
        elif _digest(path) != expected:
            issues.append(f"Q-FILE-02: {path.name} does not match its recorded digest")

    # A record is the case's place in the repository. An absolute path still
    # resolves, which is how a case outside the repository is named.
    case_digest = manifest.get("case_digest")
    case_path = ROOT / str(manifest.get("case") or "")
    if not case_digest:
        issues.append("Q-CASE-02: the manifest records no case digest")
    elif not case_path.is_file():
        issues.append(f"Q-CASE-02: the case {manifest.get('case')} is not in this checkout")
    elif _digest(case_path) != case_digest:
        issues.append(f"Q-CASE-03: the card is behind its case {manifest.get('case')}")
    return issues


def publish(built_dir: str | Path, published_dir: str | Path) -> Path:
    """Copy a built card into the tracked tree a site reads.

    Only the two artifacts a reader opens travel: the PDF for print and the
    WebP for screen. The manifest travels with them, its `digests` cut down to
    what actually travelled, so `check_published` reads a record of this
    directory rather than of the machine that built it. `card.html` stays
    behind because it names the faces by absolute file URI, and the PNG stays
    behind because it is the page at print scale -- megabytes of grain that no
    screen asks for.
    """
    built = Path(built_dir)
    target = Path(published_dir)
    for name in ("card.pdf", "card.webp"):
        if not (built / name).is_file():
            raise ValueError(f"{built} has no {name}; build the card before publishing it")
    target.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((built / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("case"):
        manifest["case"] = case_record(manifest["case"])
    for name in ("card.pdf", "card.webp"):
        (target / name).write_bytes((built / name).read_bytes())
    manifest["digests"] = {kind: manifest["digests"][kind] for kind in ("pdf", "webp")}
    (target / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


def check_case(case_path: str | Path, theme: str | None = None) -> list[str]:
    """Rule pass over a case before anything is rendered."""
    issues: list[str] = []
    try:
        case = load_case(case_path)
        html = render_html(case, theme)
    except Exception as exc:
        return [f"Q-CASE-01: {exc}"]
    if 'data-folio-seal' not in html:
        issues.append("Q-SEAL-01: the renderer did not emit a seal")
    if not seal_text(case):
        issues.append("Q-SEAL-02: the seal carries no text")
    if not quote_present(html, str(case["quote"]).strip(), geometry_for(case)):
        issues.append("Q-TYPE-01: the quote is not in the rendered HTML")
    return issues


def list_cases(root: Path = FIXTURES) -> list[Path]:
    return sorted(p.parent for p in root.glob("*/card.yaml"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compile a quote card, or check one already built.")
    parser.add_argument("--case", help="Case directory (or its card.yaml).")
    parser.add_argument("--out", help="Output root (default: dist/quote).")
    parser.add_argument("--theme", help="FOLIO_THEME scheme name.")
    parser.add_argument("--check", metavar="DIR", help="Check a built card directory.")
    parser.add_argument("--check-published", metavar="DIR",
                        help="Check a tracked card directory under assets/quote.")
    parser.add_argument("--publish", metavar="DIR",
                        help="Build every official case, then copy the published set into DIR.")
    parser.add_argument("--list", action="store_true", help="List the official cases.")
    parser.add_argument("--dsf", type=int, default=1,
                        help="Screenshot scale; 2 doubles the PNG's pixels (default: 1).")
    args = parser.parse_args(argv)

    if args.list:
        rows = []
        for path in list_cases():
            case = load_case(path)
            rows.append((str(path.relative_to(ROOT)), language_of(str(case["quote"])),
                         case["writing"], seal_text(case)))
        width = max((len(row[0]) for row in rows), default=0)
        for path, language, writing, seal in rows:
            print(f"{path.ljust(width)}  {language}  {writing.ljust(10)}  seal {seal}")
        return 0

    theme = args.theme or os.environ.get("FOLIO_THEME") or None

    if args.check:
        issues = check(args.check)
        for issue in issues:
            print(f"ERROR: {issue}")
        if issues:
            return 1
        print(f"OK: {args.check}: seal in the corner, page and digests match")
        return 0

    if args.check_published:
        issues = check_published(args.check_published)
        for issue in issues:
            print(f"ERROR: {issue}")
        if issues:
            return 1
        print(f"OK: {args.check_published}: published card matches its manifest and its case")
        return 0

    if args.publish:
        for case_path in list_cases():
            issues = check_case(case_path, theme)
            if issues:
                for issue in issues:
                    print(f"ERROR: {issue}")
                return 1
            built = build(case_path, args.out, theme, args.dsf)
            issues = check(built)
            if issues:
                for issue in issues:
                    print(f"ERROR: {issue}")
                return 1
            target = publish(built, Path(args.publish) / built.name)
            print(f"OK: {target.relative_to(ROOT) if target.is_relative_to(ROOT) else target}: "
                  "card.pdf, card.webp, manifest.json")
        return 0

    if not args.case:
        parser.error("--case, --check, --check-published, --publish or --list is required")

    issues = check_case(args.case, theme)
    if issues:
        for issue in issues:
            print(f"ERROR: {issue}")
        return 1
    try:
        out = build(args.case, args.out, theme, args.dsf)
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1
    issues = check(out)
    if issues:
        for issue in issues:
            print(f"ERROR: {issue}")
        return 1
    print(f"OK: {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}: "
          "card.pdf, card.png, card.webp, manifest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
