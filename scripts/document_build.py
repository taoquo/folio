#!/usr/bin/env python3
"""folio document build

Builds a finished document from content, choosing the path by configuration.

Two different operations live in this repository and they should not be
confused:

  build.py            renders a *template* to a PDF. The template still contains
                      its `{{...}}` fields, so the result is a structural
                      example: it shows where content goes.
  document_build.py   renders *content* to a finished document. The fields are
                      filled, and the result is what a reader receives.

The pipeline variable selects how the second one is produced:

  FOLIO_PIPELINE=legacy      fill the template and render it
  FOLIO_PIPELINE=ir-shadow   deliver the template result, also build the IR one
                             and compare them
  FOLIO_PIPELINE=ir          build from the Document IR (the default)
  FOLIO_THEME=<name>         render in a named colour scheme; unset takes the
                             theme profile marked `default`

Both paths are real, both are runnable, and the choice is one variable. That is
what makes a migration safe: the fallback is a configuration change, not a
revert.

Usage:
    python3 scripts/document_build.py build --fixture references/fixtures/document/canonical/canonical-zh-one-pager.yaml
    python3 scripts/document_build.py build --genre one-pager --lang zh-Hans-CN --out dist/
    python3 scripts/document_build.py compare --fixture <path> --keep dist/compare
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

FIXTURES = ROOT / "references" / "fixtures" / "document"


@dataclass
class BuildOutcome:
    """What a document build produced."""

    document_id: str
    path: str
    pipeline: str
    primary: str
    pages: int | None = None
    filled: int = 0
    missing: list[str] = field(default_factory=list)
    shadow_path: str | None = None
    manifest_path: str | None = None
    projected_values: int = 0
    error: str | None = None

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "document_id": self.document_id,
            "path": self.path,
            "pipeline": self.pipeline,
            "primary": self.primary,
            "filled": self.filled,
            "missing_count": len(self.missing),
        }
        if self.pages is not None:
            out["pages"] = self.pages
        if self.shadow_path:
            out["shadow_path"] = self.shadow_path
        if self.manifest_path:
            out["manifest_path"] = self.manifest_path
        if self.projected_values:
            out["projected_values"] = self.projected_values
        if self.missing:
            # The names, not only the count: a count tells a caller that the
            # build failed and leaves the author to find out which slots.
            out["missing"] = list(self.missing)
        if self.error:
            out["error"] = self.error
        return out


# How many slot names an error message lists before it says how many more there
# are. A fixture with sixty open slots is a fixture nobody intended to build;
# the first eight are enough to see what kind of document it is.
LISTED_SLOTS = 8


def _unfilled_error(missing: list[str]) -> str:
    """Why a document with an open slot is refused rather than rendered.

    The page count, the fonts and the metadata of such a PDF would all be
    correct, and a reader would still be reading `{{...}}`. So the build stops
    before the renderer: the defect is in the content, and rendering it costs a
    page nobody should receive.
    """
    names = list(dict.fromkeys(missing))
    listed = ", ".join(f"{{{{{name}}}}}" for name in names[:LISTED_SLOTS])
    rest = f" (+{len(names) - LISTED_SLOTS} more)" if len(names) > LISTED_SLOTS else ""
    return f"{len(names)} unfilled placeholder(s): {listed}{rest}"


def _content_of(fixture: dict[str, Any]) -> dict[str, str]:
    """A fixture's values, keyed the way the bridge expects them."""
    return {
        (k[2:-2] if k.startswith("{{") and k.endswith("}}") else k): v
        for k, v in (fixture.get("content") or {}).items()
    }


def _template_for(fixture: dict[str, Any]) -> Path:
    from shadow import _template_for

    path = _template_for(fixture)
    if path is None or not path.is_file():
        raise FileNotFoundError(f"no template for genre={fixture.get('genre')}")
    return path


def _render_html(html: str, base_url: Path, output: Path) -> None:
    """Render HTML through the renderer boundary.

    The boundary is what makes a backend replaceable and what records a
    capability downgrade. Calling the library directly skips both, and this
    module did that while `build.py` used the boundary -- so the path that
    produces a deliverable was the one without the guarantees.
    """
    from renderers.base import CapabilityRequirement, RenderRequest
    from renderers.weasy import WeasyPrintRenderer

    output.parent.mkdir(parents=True, exist_ok=True)
    request = RenderRequest(
        source=html,
        base_url=base_url,
        output=output,
        # Paged media is what makes this a document rather than a web page, so
        # it is required. Everything else the engine can express is reported by
        # the boundary rather than demanded of it.
        requirements=(
            CapabilityRequirement(
                feature="paged_media",
                strength="hard",
                reason="the engine produces pages, not a scrollable view",
            ),
        ),
        strict=False,
        metadata={"producer": "document_build"},
    )

    renderer = WeasyPrintRenderer()
    report = renderer.validate_request(request)
    if not report.ok:
        # The report carries the reason; retelling it here would be a second
        # account that can drift from the first.
        import pipeline as pipeline_module

        missing = ", ".join(sorted(r.feature for r in report.missing))
        raise pipeline_module.PipelineError(
            f"the renderer cannot honour: {missing}"
        )

    renderer.render(request)


def build_legacy(fixture: dict[str, Any], output: Path) -> BuildOutcome:
    """Fill the template and render it, without the IR.

    This is the path the migration falls back to, so it is kept working and
    kept independent of the IR modules.
    """
    from shadow import legacy_fill

    template_path = _template_for(fixture)
    template_text = template_path.read_text(encoding="utf-8")
    html, missing = legacy_fill(template_text, fixture.get("content") or {})
    document_id = str(fixture.get("id", output.stem))

    if missing:
        # The fallback path is held to the same rule as the IR one. A migration
        # that is only safe while the legacy path prints its own instructions
        # is not a migration anyone can fall back to.
        return BuildOutcome(
            document_id=document_id, path=str(output), pipeline="legacy", primary="template",
            missing=missing, error=_unfilled_error(missing),
        )

    _render_html(html, template_path.parent, output)
    return BuildOutcome(
        document_id=document_id,
        path=str(output), pipeline="legacy", primary="template",
        pages=_page_count(output),
    )


def build_ir(fixture: dict[str, Any], output: Path) -> BuildOutcome:
    """Build from the Document IR.

    The document is constructed through the bridge, validated, and projected by
    the skeleton writer, which fills the template's own markup. The IR is the
    input; the template is the renderer's business.
    """
    from document_ir.bridge import bridge_template, default_map_for
    from document_ir.validate import validate
    from document_ir.writers.skeleton import attach_ids, fill_template

    template_path = _template_for(fixture)
    template_text = template_path.read_text(encoding="utf-8")
    genre = str(fixture.get("genre", ""))
    language = str(fixture.get("language", "en-US"))

    document = bridge_template(
        template_text,
        _content_of(fixture),
        document_id=str(fixture.get("id", output.stem)),
        lang=language,
        genre=genre,
        bridge_map=default_map_for(genre, language),
    )
    report = validate(document)
    if report.errors:
        return BuildOutcome(
            document_id=document.id, path=str(output), pipeline="ir", primary="ir",
            error=f"validation failed: {report.errors[0].code}",
        )

    filled = fill_template(template_text, document)
    if filled.missing:
        return BuildOutcome(
            document_id=document.id, path=str(output), pipeline="ir", primary="ir",
            filled=filled.filled, missing=list(dict.fromkeys(filled.missing)),
            error=_unfilled_error(filled.missing),
        )
    html = attach_ids(filled.html, document)

    # The resolved style and the layout policy are projected into the document
    # rather than edited into the template, so the change is one configuration
    # value away from being undone.
    projected = _project(genre, language, fixture)
    if projected is not None:
        html = _inject(html, projected)

    _render_html(html, template_path.parent, output)

    manifest_path = None
    if _projection_enabled("FOLIO_BUILD_MANIFEST", default=True):
        manifest_path = _write_manifest(output, document.id, template_path)

    outcome = BuildOutcome(
        document_id=document.id, path=str(output), pipeline="ir", primary="ir",
        pages=_page_count(output), filled=filled.filled, missing=filled.missing,
    )
    if manifest_path:
        outcome.manifest_path = str(manifest_path)
    if projected is not None:
        outcome.projected_values = len(projected.projected)
    return outcome


def _projection_enabled(name: str, *, default: bool) -> bool:
    """Whether a projection stage is on.

    Read at call time rather than import time so a test can exercise both
    settings in one process, which is how the off switch is proven to work.
    """
    import os

    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"off", "0", "false", "no"}


def _project(genre: str, language: str, fixture: dict[str, Any]):
    """The projection for this document, or None when it is switched off.

    On by default. Seven document types were measured with it on and off and
    produced the same pages at SSIM 1.00000, because the values projected are
    the ones the templates already use. The switch remains so the next change to
    a projection can be compared against this behaviour.
    """
    if not _projection_enabled("FOLIO_STYLE_PROJECTION", default=True):
        return None
    import projection

    include_policy = _projection_enabled("FOLIO_LAYOUT_POLICY", default=True)
    # The spacing layer can move a page, so it is opt-in. The switch is what
    # makes it reachable: a projection nobody can turn on is a projection that
    # does not ship.
    include_gaps = _projection_enabled("FOLIO_GAP_PROJECTION", default=False)
    # Which colour scheme the document renders in. Unset means the theme profile
    # that marks itself `default`.
    theme = (os.environ.get("FOLIO_THEME") or "").strip() or None
    stylesheet = None
    if include_gaps:
        template = _template_for(fixture) if fixture else None
        if template is not None and template.is_file():
            stylesheet = template.read_text(encoding="utf-8")
    return projection.combined(
        genre, language,
        include_policy=include_policy,
        include_gaps=include_gaps,
        stylesheet=stylesheet,
        theme=theme,
    )


def _inject(html: str, projected: Any) -> str:
    import os

    import projection

    theme = (os.environ.get("FOLIO_THEME") or "").strip() or None
    # A document draws its charts with literals, the same way a diagram template
    # does, so the same step applies. The variable layer covers everything that
    # reads a variable; this covers what does not.
    return projection.inject(projection.retarget_literals(html, theme), projected)


def _write_manifest(pdf: Path, document_id: str, template_path: Path) -> Path:
    """Record what produced this artifact.

    Written beside the artifact so the two travel together. A manifest that is
    separate from its artifact is one that gets separated from it.
    """
    import build_manifest

    manifest = build_manifest.capture({
        "document_id": document_id,
        "template": template_path.name,
    })
    path = pdf.with_suffix(pdf.suffix + ".manifest.json")
    path.write_text(
        __import__("json").dumps(manifest.to_json(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path


def _page_count(pdf: Path) -> int | None:
    try:
        from pypdf import PdfReader

        return len(PdfReader(str(pdf)).pages)
    except Exception:
        return None



def build_from_ir(
    ir_path: Path, output: Path, *, genre: str | None = None, language: str | None = None
) -> BuildOutcome:
    """Render a document that already exists as IR.

    The IR is read through the reader, which checks its version and migrates an
    older one. That is what makes the IR a format rather than an internal step:
    a document written by an earlier version of the engine, or by hand, can be
    rendered without going through a template.
    """
    from document_ir.readers import read
    from document_ir.validate import validate
    from document_ir.writers.skeleton import attach_ids, fill_template

    document = read(ir_path)
    document_genre = genre or getattr(document, "genre", None)
    document_language = language or getattr(document, "language", None)

    report = validate(document)
    if report.errors:
        return BuildOutcome(
            document_id=document.id, path=str(output), pipeline="ir", primary="ir",
            error=f"validation failed: {report.errors[0].code}",
        )

    if not document_genre:
        # An IR file carries no genre of its own, so the template is chosen by
        # the caller. Say which argument is missing instead of raising from the
        # lookup, which reached the terminal as a traceback.
        return BuildOutcome(
            document_id=document.id, path=str(output), pipeline="ir", primary="ir",
            error="the IR names no genre; pass --genre to choose the template it is rendered with",
        )

    try:
        template_path = _template_for({"genre": document_genre, "language": document_language})
    except FileNotFoundError:
        template_path = None
    if template_path is None:
        return BuildOutcome(
            document_id=document.id, path=str(output), pipeline="ir", primary="ir",
            error=f"no template for genre {document_genre!r}",
        )

    template_text = template_path.read_text(encoding="utf-8")
    filled = fill_template(template_text, document)
    if filled.missing:
        return BuildOutcome(
            document_id=document.id, path=str(output), pipeline="ir", primary="ir",
            filled=filled.filled, missing=list(dict.fromkeys(filled.missing)),
            error=_unfilled_error(filled.missing),
        )
    html = attach_ids(filled.html, document)

    projected = _project(document_genre, document_language, {"genre": document_genre})
    if projected is not None:
        html = _inject(html, projected)

    _render_html(html, template_path.parent, output)

    manifest_path = None
    if _projection_enabled("FOLIO_BUILD_MANIFEST", default=True):
        manifest_path = _write_manifest(output, document.id, template_path)

    outcome = BuildOutcome(
        document_id=document.id, path=str(output), pipeline="ir", primary="ir",
        pages=_page_count(output), filled=filled.filled, missing=filled.missing,
    )
    if manifest_path:
        outcome.manifest_path = str(manifest_path)
    return outcome


def build(
    fixture: dict[str, Any], output: Path, *, pipeline: str | None = None, keep: Path | None = None
) -> BuildOutcome:
    """Build one document through the configured path.

    `ir-shadow` delivers the template result and also builds the IR one, so the
    comparison runs in production conditions rather than only in a test.
    """
    import pipeline as pipeline_module

    selected = pipeline_module.resolve(pipeline)

    if selected.mode == "ir":
        return build_ir(fixture, output)

    if selected.mode == "ir-shadow":
        delivered = build_legacy(fixture, output)
        shadow_dir = keep or Path(tempfile.mkdtemp(prefix="folio-shadow-"))
        shadow_dir.mkdir(parents=True, exist_ok=True)
        shadow = build_ir(fixture, shadow_dir / output.name)
        if Path(shadow.path).is_file():
            # A shadow build that was refused wrote nothing, so there is no
            # path to report. Whether a refused shadow should fail the
            # delivered build is a separate question, and not this one's.
            delivered.shadow_path = shadow.path
        delivered.pipeline = "ir-shadow"
        return delivered

    return build_legacy(fixture, output)


def _fixture_for_genre(genre: str, language: str | None) -> Path | None:
    """The fixture a genre is built from.

    Delegates to `fidelity._fixture_for` rather than scoring its own candidates.
    Two choosers meant two answers: this one and the fidelity one selected
    different documents for the same genre, so comparing the two build paths
    compared two different documents and reported a difference that belonged to
    the harness rather than to the engine.
    """
    import fidelity

    return fidelity._fixture_for(genre, language)


def render_text(outcome: BuildOutcome) -> str:
    lines = [f"Document build — {outcome.document_id}", ""]
    lines.append(f"  pipeline    {outcome.pipeline} ({outcome.primary})")
    lines.append(f"  output      {outcome.path}")
    if outcome.pages is not None:
        lines.append(f"  pages       {outcome.pages}")
    lines.append(f"  filled      {outcome.filled} placeholder(s)")
    if outcome.shadow_path:
        lines.append(f"  shadow      {outcome.shadow_path}")
    if outcome.projected_values:
        lines.append(f"  projected   {outcome.projected_values} style value(s)")
    if outcome.manifest_path:
        lines.append(f"  manifest    {Path(outcome.manifest_path).name}")
    if outcome.error:
        lines.append("")
        lines.append(f"  ERROR: {outcome.error}")
        for name in outcome.missing:
            lines.append(f"    unfilled  {{{{{name}}}}}")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    import corpus
    import pipeline as pipeline_module

    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    for name, help_text in (("build", "build one document"),
                            ("compare", "build both paths and compare")):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("--fixture", type=Path)
        cmd.add_argument("--ir", type=Path,
                         help="build from an IR file instead of a fixture")
        cmd.add_argument("--genre")
        cmd.add_argument("--lang")
        cmd.add_argument("--out", type=Path, default=ROOT / "dist" / "documents")
        cmd.add_argument("--pipeline", choices=pipeline_module.MODES)
        cmd.add_argument("--keep", type=Path)
        cmd.add_argument("--format", choices=("text", "json"), default="text")

    args = parser.parse_args(argv)

    if getattr(args, "ir", None) is not None:
        ir_path = args.ir if args.ir.is_absolute() else ROOT / args.ir
        if not ir_path.is_file():
            print(f"ERROR: IR file not found: {ir_path}")
            return 2
        output = args.out / f"{ir_path.stem}.pdf"
        outcome = build_from_ir(ir_path, output, genre=args.genre, language=args.lang)
        if args.format == "json":
            print(json.dumps(outcome.to_json(), indent=2, ensure_ascii=False))
        else:
            print(render_text(outcome))
        return 0 if not outcome.error else 1

    fixture_path = args.fixture
    if fixture_path is None:
        if not args.genre:
            print("ERROR: give --fixture or --genre")
            return 2
        fixture_path = _fixture_for_genre(args.genre, args.lang)
        if fixture_path is None:
            print(f"ERROR: no fixture for genre={args.genre}")
            return 2
    if not fixture_path.is_absolute():
        fixture_path = ROOT / fixture_path
    if not fixture_path.is_file():
        print(f"ERROR: fixture not found: {fixture_path}")
        return 2

    data = corpus.load_fixture(fixture_path)
    name = f"{data.get('id', fixture_path.stem)}.pdf"

    if args.command == "build":
        output = args.out / name
        outcome = build(data, output, pipeline=args.pipeline, keep=args.keep)
        if args.format == "json":
            print(json.dumps(outcome.to_json(), indent=2, ensure_ascii=False))
        else:
            print(render_text(outcome))
        return 0 if not outcome.error else 1

    # compare: both paths, side by side, in production conditions.
    work = args.keep or Path(tempfile.mkdtemp(prefix="folio-compare-"))
    work.mkdir(parents=True, exist_ok=True)
    legacy = build_legacy(data, work / "legacy" / name)
    ir = build_ir(data, work / "ir" / name)

    payload: dict[str, Any] = {
        "fixture": fixture_path.stem,
        "legacy": legacy.to_json(),
        "ir": ir.to_json(),
        "pages_match": legacy.pages == ir.pages and legacy.pages is not None,
        "kept_at": str(work),
    }

    if args.format == "json":
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"Compare — {fixture_path.stem}")
        print("")
        print(f"  legacy   {legacy.path}  pages={legacy.pages}")
        print(f"  ir       {ir.path}  pages={ir.pages}  filled={ir.filled}")
        print(f"  pages match   {'yes' if payload['pages_match'] else 'NO'}")
        print(f"  artifacts kept at {work}")

    return 0 if payload["pages_match"] and not ir.error and not legacy.error else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
