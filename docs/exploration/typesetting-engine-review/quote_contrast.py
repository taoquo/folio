#!/usr/bin/env python3
"""Contrast of the quote card's ink ramp against its paper and card surfaces.

Run from the repository root:

    .venv-weasy/bin/python docs/exploration/typesetting-engine-review/quote_contrast.py

The ramp is derived in quote_card.palette(): five tones between the theme's
text colour and its paper. The card sets its source line in `ink-4`.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

import quote_card  # noqa: E402


def luminance(hex_colour: str) -> float:
    value = hex_colour.lstrip("#")
    channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: str, b: str) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def main() -> int:
    palette = quote_card.palette(None)
    for key in ("ink1", "ink2", "ink3", "ink4", "ink5"):
        colour = palette[key]
        print(f"{key} {colour}  on paper {contrast(colour, palette['paper']):.2f}:1"
              f"  on card {contrast(colour, palette['card']):.2f}:1")
    print(f"seal {palette['seal']}  on paper {contrast(palette['seal'], palette['paper']):.2f}:1")
    print(f"qing {palette['qing']}  on paper {contrast(palette['qing'], palette['paper']):.2f}:1")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
