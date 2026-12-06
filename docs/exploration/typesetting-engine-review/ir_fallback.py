#!/usr/bin/env python3
"""Measure how much of each showcase fixture the Document IR can model.

Run from the repository root:

    .venv-weasy/bin/python docs/exploration/typesetting-engine-review/ir_fallback.py

For every fixture under references/fixtures/document/showcase/ this builds the
Document through the real path (document_build._content_of -> bridge_template
-> validate) and counts the blocks whose type is raw_fallback. It reads nothing
else and writes nothing.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

import corpus  # noqa: E402
import document_build as db  # noqa: E402
from document_ir.bridge import bridge_template, default_map_for  # noqa: E402
from document_ir.validate import validate  # noqa: E402


def main() -> int:
    rows = []
    for path in sorted((ROOT / "references" / "fixtures" / "document" / "showcase").glob("*.yaml")):
        fixture = corpus.load_fixture(path)
        genre = str(fixture.get("genre", ""))
        language = str(fixture.get("language", "en-US"))
        template = db._template_for(fixture).read_text(encoding="utf-8")
        document = bridge_template(
            template,
            db._content_of(fixture),
            document_id=str(fixture.get("id", path.stem)),
            lang=language,
            genre=genre,
            bridge_map=default_map_for(genre, language),
        )
        report = validate(document)
        nodes = list(document.walk())
        fallback = sum(1 for node in nodes if node.type == "raw_fallback")
        codes: dict[str, int] = {}
        for diagnostic in list(report.errors) + list(report.warnings):
            codes[diagnostic.code] = codes.get(diagnostic.code, 0) + 1
        rows.append((path.stem, language, len(nodes), fallback, len(report.errors), codes))

    print(f"{'fixture':22s} {'lang':10s} {'blocks':>6s} {'raw_fallback':>12s} {'errors':>6s}  diagnostics")
    for name, language, total, fallback, errors, codes in rows:
        print(f"{name:22s} {language:10s} {total:6d} {fallback:12d} {errors:6d}  {codes}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
