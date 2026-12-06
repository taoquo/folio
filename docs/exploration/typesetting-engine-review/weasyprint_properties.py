#!/usr/bin/env python3
"""Which typographic CSS properties the installed WeasyPrint knows.

Run from the repository root:

    .venv-weasy/bin/python docs/exploration/typesetting-engine-review/weasyprint_properties.py

A property being registered means the parser accepts it. It does not prove the
rendered output is right; verify each one in a render before relying on it.
"""

from __future__ import annotations

import weasyprint
from weasyprint.css import computed_values
from weasyprint.css.validation import expanders, properties

WANTED = [
    "line-break", "word-break", "overflow-wrap", "text-wrap", "text-spacing-trim",
    "hanging-punctuation", "font-feature-settings", "font-variant-numeric",
    "font-variant-caps", "font-variant-ligatures", "hyphens", "orphans", "widows",
    "break-inside", "break-before", "break-after", "text-align-last", "tab-size",
    "font-kerning", "text-justify", "white-space", "text-align", "letter-spacing",
    "word-spacing", "text-indent", "column-count", "float", "direction",
    "unicode-bidi", "text-decoration-skip-ink", "ruby-position", "text-emphasis",
    "font-optical-sizing", "text-rendering", "line-height-step",
]


def main() -> int:
    known = set(properties.PROPERTIES) | set(expanders.EXPANDERS) | set(
        getattr(computed_values, "INITIAL_VALUES", {}))
    print(f"weasyprint {weasyprint.__version__}: {len(known)} known property names")
    for name in WANTED:
        print(f"  {name:28s} {'yes' if name in known else 'NO'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
