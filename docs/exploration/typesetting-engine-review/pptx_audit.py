#!/usr/bin/env python3
"""Geometric audit of a built deck, for a machine without PowerPoint.

Run from the repository root:

    .venv-weasy/bin/python docs/exploration/typesetting-engine-review/pptx_audit.py
    .venv-weasy/bin/python docs/exploration/typesetting-engine-review/pptx_audit.py path/to/deck.pptx

It reports, per deck: the fonts and sizes used, text boxes whose text is
estimated to be taller than their box, shapes that leave the slide, and text
boxes that overlap by more than 10% of the smaller box.

The estimate wraps each paragraph at the box width using per-character advances
from the bundled font when one exists (LXGW WenKai, Source Serif 4) and a
fixed table otherwise. Charter is not bundled, so an English deck is measured
with the fallback table; line height falls back to 1.2 em. This is an estimate,
not a render.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import ImageFont
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[3]
EMU_PT = 12700.0
EMU_IN = 914400.0
FONTS = {
    "LXGW WenKai": ROOT / "assets" / "fonts" / "LXGWWenKai-Regular.ttf",
    "Source Serif 4": ROOT / "assets" / "fonts" / "SourceSerif4Variable-Roman.ttf",
}
_cache: dict[tuple[str, float], object] = {}


def font_for(name: str, size_pt: float):
    path = FONTS.get(name)
    key = (name, round(size_pt, 1))
    if key not in _cache:
        face = None
        if path is not None and path.is_file():
            try:
                face = ImageFont.truetype(str(path), int(round(size_pt * 4)))
            except Exception:
                face = None
        _cache[key] = face
    return _cache[key]


def is_cjk(ch: str) -> bool:
    return ("㐀" <= ch <= "鿿" or "豈" <= ch <= "﫿"
            or "　" <= ch <= "〿" or "！" <= ch <= "｠")


def advance(ch: str, name: str, size: float) -> float:
    if is_cjk(ch):
        return size
    face = font_for(name, size)
    if face is None:
        if ch in "iljItf.,;:'’!|() ":
            return size * 0.30
        if ch in "mwMW—–":
            return size * 0.88
        if ch.isupper():
            return size * 0.68
        return size * 0.52
    return face.getlength(ch) / 4.0


def line_height(name: str, size: float) -> float:
    face = font_for(name, size)
    if face is None:
        return size * 1.2
    ascent, descent = face.getmetrics()
    return (ascent + descent) / 4.0


def wrap_lines(text: str, name: str, size: float, width_pt: float) -> int:
    tokens: list[str] = []
    buffer = ""
    for ch in text:
        if is_cjk(ch) or ch == " ":
            if buffer:
                tokens.append(buffer)
                buffer = ""
            tokens.append(ch)
        else:
            buffer += ch
    if buffer:
        tokens.append(buffer)
    lines, current = 0, 0.0
    for token in tokens:
        width = sum(advance(c, name, size) for c in token)
        if current + width > width_pt and current > 0:
            lines += 1
            current = 0.0 if token == " " else width
        else:
            current += width
    return lines + (1 if current > 0 or lines == 0 else 0)


def audit(path: Path) -> None:
    prs = Presentation(path)
    width, height = prs.slide_width, prs.slide_height
    print(f"== {path.name}: {len(prs.slides)} slides, "
          f"{width / EMU_IN:.2f}x{height / EMU_IN:.2f} in")
    fonts: set[str] = set()
    sizes: set[float] = set()
    over: list[tuple] = []
    off: list[tuple] = []
    overlaps: list[tuple] = []
    for index, slide in enumerate(prs.slides, 1):
        boxes: list[tuple] = []
        for shape in slide.shapes:
            left, top, w, h = shape.left, shape.top, shape.width, shape.height
            if None in (left, top, w, h):
                continue
            if left < 0 or top < 0 or left + w > width + 1000 or top + h > height + 1000:
                off.append((index, round(left / EMU_IN, 2), round(top / EMU_IN, 2),
                            round(w / EMU_IN, 2), round(h / EMU_IN, 2)))
            if not shape.has_text_frame or not shape.text_frame.text.strip():
                continue
            total = 0.0
            for paragraph in shape.text_frame.paragraphs:
                runs = [r for r in paragraph.runs if r.text]
                if not runs:
                    continue
                size = max((r.font.size.pt if r.font.size else 18) for r in runs)
                name = next((r.font.name for r in runs if r.font.name), "?")
                fonts.add(name)
                sizes.add(round(size, 1))
                count = wrap_lines("".join(r.text for r in runs), name, size, w / EMU_PT)
                total += count * line_height(name, size)
            boxes.append((left, top, w, h, shape.text_frame.text[:28].replace("\n", " / ")))
            if total > h / EMU_PT * 1.02:
                over.append((index, shape.text_frame.text[:34].replace("\n", " / "),
                             round(total), round(h / EMU_PT), round(total / (h / EMU_PT), 2)))
        for a in range(len(boxes)):
            for b in range(a + 1, len(boxes)):
                l1, t1, w1, h1, x1 = boxes[a]
                l2, t2, w2, h2, x2 = boxes[b]
                ox = min(l1 + w1, l2 + w2) - max(l1, l2)
                oy = min(t1 + h1, t2 + h2) - max(t1, t2)
                if ox > 0 and oy > 0:
                    share = ox * oy / (min(w1 * h1, w2 * h2) or 1)
                    if share > 0.10:
                        overlaps.append((index, x1, x2, round(share, 2)))
    print("fonts:", sorted(fonts))
    print("sizes:", sorted(sizes))
    print(f"text boxes over their box: {len(over)}")
    for row in over:
        index, text, estimate, box, ratio = row
        print(f"   slide {index}  {text:<36s} est {estimate}p vs box {box}p  (x{ratio:.2f})")
    print(f"shapes off-slide: {len(off)}", off[:6])
    print(f"text-box overlaps >10%: {len(overlaps)}")
    for row in overlaps[:12]:
        index, first, second, share = row
        print(f"   slide {index}  '{first}' x '{second}'  {share:.0%}")


def main(argv: list[str]) -> int:
    paths = [Path(p) for p in argv] or [
        ROOT / "assets" / "examples" / "slides.pptx",
        ROOT / "assets" / "examples" / "slides-en.pptx",
    ]
    missing = [str(p) for p in paths if not p.is_file()]
    if missing:
        print("ERROR: no built deck at " + ", ".join(missing)
              + "; run scripts/build.py slides slides-en first")
        return 2
    for path in paths:
        audit(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
