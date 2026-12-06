#!/usr/bin/env python3
"""Two theme behaviours the review report cites.

Run from the repository root:

    .venv-weasy/bin/python docs/exploration/typesetting-engine-review/theme_checks.py

1. Naming a theme drops every non-theme profile from the projection.
2. Retargeting a template's literal colours leaves colours that exist only in
   the classic palette, so a themed document keeps classic chart colours.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

import projection  # noqa: E402

MARKUP = '<rect fill="#C97A63"/><rect fill="#B83D2E"/>'


def main() -> int:
    base = projection.style_projection("one-pager", "zh-Hans-CN")
    print(f"no theme: {len(base.projected)} variables")
    for theme in ("folio-forest-v1", "folio-slate-v1"):
        themed = projection.style_projection("one-pager", "zh-Hans-CN", theme=theme)
        dropped = sorted(set(base.projected) - set(themed.projected))
        print(f"{theme}: {len(themed.projected)} variables; dropped {dropped}")
        for name in dropped:
            print(f"    {name} came from {base.sources.get(name)}")
        print(f"    skipped: {themed.skipped}")
        print(f"    retarget: {projection.retarget_literals(MARKUP, theme=theme)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
