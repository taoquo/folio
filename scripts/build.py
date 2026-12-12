#!/usr/bin/env python3
"""folio build & check

Usage:
    python3 scripts/build.py                      # build all examples (HTML + diagrams + PPTX)
    python3 scripts/build.py resume               # build one template, print pages + fonts
    python3 scripts/build.py --check              # scan templates for CSS rule violations
    python3 scripts/build.py --check -v           # verbose (show each scanned file)
    python3 scripts/build.py --sync               # check CSS token drift across templates
    python3 scripts/build.py --check-index        # check homepage miniature parity (EN vs ZH)
    python3 scripts/build.py --doctor             # check local PDF/PPTX/diagram dependencies
    python3 scripts/build.py --verify             # build all + page count + font checks
    python3 scripts/build.py --verify resume-en   # one target: page count and fonts, nothing written
    python3 scripts/build.py --check-placeholders           # scan every published artifact (HTML, built PDFs)
    python3 scripts/build.py --check-placeholders path/to/doc.html
    python3 scripts/build.py --check-orphans      # scan example PDFs for orphan text
    python3 scripts/build.py --check-orphans path/to/doc.pdf
    python3 scripts/build.py --check-rhythm       # warn on monotonous slide sequences
    python3 scripts/build.py --check-rhythm slides slides-en
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any

import corpus as _corpus
import document_build as _document_build  # A document example is built from the IR.
from diagram_geometry import validate_diagram_html
from diagram_render_svg import render_diagram_svg
from diagram_semantic_planning import plan_architecture_from_text
from page_contracts import HTML_TARGETS, PPTX_TARGETS  # Re-export for existing callers.
from pdf_metadata import set_pdf_metadata  # Re-export for existing build callers.
from shared import (
    COOL_GRAY_BLOCKLIST,
    DEMOS,
    DIAGRAMS,
    EXAMPLES,
    GENERATED_DIAGRAM_PDF,
    GENERATED_DIAGRAM_PNG,
    GENERATED_DIAGRAM_SVG,
    ROOT,
    TEMPLATES,
    TOKENS_FILE,
)

from drawing.layout.elk import elk_available

HOST_INTEGRATION_TARGETS = (
    "host-a4-long-doc",
    "host-letter-document",
    "host-a4-chinese",
    "host-slide-16x9",
)

# Diagram HTMLs live in a separate directory and have no page-count contract.
DIAGRAM_TARGETS: dict[str, str] = {
    "diagram-architecture": "architecture.html",
    "diagram-flowchart":    "flowchart.html",
    "diagram-quadrant":     "quadrant.html",
    "diagram-bar-chart":    "bar-chart.html",
    "diagram-line-chart":   "line-chart.html",
    "diagram-donut-chart":  "donut-chart.html",
    "diagram-state-machine": "state-machine.html",
    "diagram-timeline":      "timeline.html",
    "diagram-swimlane":      "swimlane.html",
    "diagram-tree":          "tree.html",
    "diagram-layer-stack":   "layer-stack.html",
    "diagram-venn":          "venn.html",
    "diagram-candlestick":   "candlestick.html",
    "diagram-waterfall":     "waterfall.html",
}
DIAGRAM_ARTIFACT_TARGETS: dict[str, dict[str, str]] = {
    "artifact-architecture-demo": {
        "text": "references/fixtures/architecture-demo.txt",
        "title": "Agent Runtime",
        "svg": "agent-runtime-demo.svg",
        "png": "agent-runtime-demo.png",
        "pdf": "agent-runtime-demo.pdf",
        "showcase": {
            "basename": "demo-architecture",
            "eyebrow": "Architecture Demo",
            "heading": "Agent Runtime",
            "alt": "Agent runtime architecture",
            "caption": "A request-driven agent runtime showing gateway ingress, planning, model execution, tool use, retrieval memory, and observability in Folio's warm editorial language.",
        },
    },
    "artifact-workflow-engine-demo": {
        "text": "references/fixtures/workflow-engine-demo.txt",
        "title": "Workflow Engine",
        "svg": "workflow-engine-demo.svg",
        "png": "workflow-engine-demo.png",
        "pdf": "workflow-engine-demo.pdf",
        "showcase": {
            "basename": "demo-workflow-engine",
            "eyebrow": "Architecture Demo",
            "heading": "Workflow Engine",
            "alt": "Workflow engine architecture",
            "caption": "A workflow orchestration case showing gateway ingress, orchestration, worker execution, state persistence, and event-based continuation.",
        },
    },
    "artifact-data-platform-demo": {
        "text": "references/fixtures/data-platform-demo.txt",
        "title": "Data Platform",
        "svg": "data-platform-demo.svg",
        "png": "data-platform-demo.png",
        "pdf": "data-platform-demo.pdf",
        "showcase": {
            "basename": "demo-data-platform",
            "eyebrow": "Architecture Demo",
            "heading": "Data Platform",
            "alt": "Data platform architecture",
            "caption": "A policy-driven data platform diagram showing stream ingest, transform, warehouse serving, and supporting read paths through one reusable grammar.",
        },
    },
    "artifact-uml-class-demo": {
        "drawing": "references/fixtures/v4/uml-class.json",
        "svg": "uml-class-demo.svg",
        "png": "uml-class-demo.png",
        "pdf": "uml-class-demo.pdf",
        "showcase": {
            "basename": "demo-uml-class",
            "eyebrow": "UML Class Demo",
            "heading": "Agent Session Model",
            "alt": "Agent session model UML class diagram",
            "caption": "A standalone UML class artifact covering session ownership, runnable step interfaces, tool-call execution, retrieval memory, and enum-backed lifecycle state.",
        },
    },
    "artifact-flowchart-v2-demo": {
        "drawing": "references/fixtures/flowchart/branching.json",
        "svg": "flowchart-v2-demo.svg",
        "png": "flowchart-v2-demo.png",
        "pdf": "flowchart-v2-demo.pdf",
        "showcase": {
            "basename": "demo-flowchart-v2",
            "eyebrow": "Drawing DSL",
            "heading": "Drawing Review Flow",
            "alt": "Flowchart for deterministic drawing review",
            "caption": "A typed Flowchart artifact with decisions, branch labels, orthogonal routing, accessible SVG metadata, and deterministic validation.",
        },
    },
}

_PDF_BUILD_DEPS: tuple[Any | None, Any | None, str | None] | None = None
_HOST_INTEGRATION_RESULTS: dict[str, dict[str, Any]] | None = None


def _dependency_fix_hint() -> str:
    return (
        "Fix: macOS: brew install pango librsvg poppler; "
        "Debian/Ubuntu: sudo apt-get install -y libpango-1.0-0 "
        "libpangoft2-1.0-0 libgdk-pixbuf-2.0-0 libcairo2 libglib2.0-0 "
        "shared-mime-info librsvg2-bin poppler-utils fonts-noto-cjk; "
        "Python: python3 -m pip install weasyprint pypdf python-pptx"
    )


def _format_dependency_error(message: str) -> str:
    return f"dependency load failed: {message}. {_dependency_fix_hint()}"


def _load_diagram_exporters():
    from diagram_export import export_pdf, export_png

    return export_pdf, export_png


# ------------------------- build -------------------------

def infer_author() -> str:
    """Infer author name from git config or environment.

    Priority:
    1. git config user.name
    2. FOLIO_AUTHOR env var
    3. fallback to "Folio"
    """
    try:
        result = subprocess.run(
            ["git", "config", "user.name"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    except FileNotFoundError:
        pass

    if env_author := os.environ.get("FOLIO_AUTHOR"):
        return env_author

    return "Folio"


def _fallback_weasy_html():
    fallback = ROOT / ".venv-weasy" / "bin" / "python"
    if not fallback.exists():
        return None

    class FallbackHTML:
        def __init__(self, source: str | None = None, base_url: str | None = None, string: str | None = None):
            self.source = source
            self.string = string
            self.base_url = base_url or (str(Path(source).parent) if source else str(ROOT))

        def write_pdf(self, target: str) -> None:
            if self.string is not None:
                script = (
                    "from weasyprint import HTML\n"
                    "import sys\n"
                    "HTML(string=sys.stdin.read(), base_url=sys.argv[2]).write_pdf(sys.argv[1])\n"
                )
                result = subprocess.run(
                    [str(fallback), "-c", script, target, self.base_url],
                    input=self.string,
                    capture_output=True,
                    text=True,
                    check=False,
                )
            else:
                script = (
                    "from weasyprint import HTML\n"
                    "import sys\n"
                    "HTML(sys.argv[1], base_url=sys.argv[3]).write_pdf(sys.argv[2])\n"
                )
                result = subprocess.run(
                    [str(fallback), "-c", script, self.source, target, self.base_url],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            if result.returncode != 0:
                raise RuntimeError(result.stderr.strip() or "weasyprint fallback failed")

    return FallbackHTML


def _load_pdf_build_deps() -> tuple[Any | None, Any | None, str | None]:
    global _PDF_BUILD_DEPS
    if _PDF_BUILD_DEPS is not None:
        return _PDF_BUILD_DEPS
    try:
        from pypdf import PdfReader
        from weasyprint import HTML
    except ImportError:
        _PDF_BUILD_DEPS = (None, None, "missing deps: pip install weasyprint pypdf --break-system-packages")
        return _PDF_BUILD_DEPS
    except OSError as exc:
        fallback_html = _fallback_weasy_html()
        if fallback_html is None:
            _PDF_BUILD_DEPS = (None, None, _format_dependency_error(str(exc)))
            return _PDF_BUILD_DEPS
        try:
            from pypdf import PdfReader
        except ImportError:
            _PDF_BUILD_DEPS = (None, None, "missing deps: pip install pypdf --break-system-packages")
            return _PDF_BUILD_DEPS
        _PDF_BUILD_DEPS = (fallback_html, PdfReader, None)
        return _PDF_BUILD_DEPS
    _PDF_BUILD_DEPS = (HTML, PdfReader, None)
    return _PDF_BUILD_DEPS



def render_html_to_pdf(source_html, base_url: Path, output: Path) -> None:
    """Render HTML to PDF through the renderer boundary.

    Every PDF this repository produces goes through here, so the engine is
    reached in exactly one place. That is what makes the adapter a boundary
    rather than a suggestion: a second engine becomes a change to this
    function, not a search across four call sites.

    `source_html` is either a path to an HTML file or the HTML itself, which
    mirrors the two forms the build already used.
    """
    from renderers.base import CapabilityRequirement, RenderRequest
    from renderers.weasy import WeasyPrintRenderer, available

    if not available():
        # The subprocess fallback exists for hosts where WeasyPrint's native
        # libraries are missing from this interpreter; it predates the adapter
        # and is kept so that path is not lost.
        fallback = _fallback_weasy_html()
        if fallback is None:
            raise RuntimeError("no usable PDF renderer")
        if Path(source_html).exists():
            fallback(source_html, base_url=str(base_url)).write_pdf(str(output))
        else:
            fallback(string=source_html, base_url=str(base_url)).write_pdf(str(output))
        return

    # Structural labels that a template promotes to placeholders keep their
    # previous wording when the author supplies nothing. Without this the build
    # would print `{{SECTION_CHANGELOG}}` onto the page.
    #
    # Both input forms need it: a path is read and rewritten, a string is
    # rewritten in place. Handling only one would leave the other printing a
    # placeholder, which is how this was first got wrong.
    from section_defaults import apply_section_defaults

    source_path = Path(source_html)
    if source_path.exists():
        source_html = apply_section_defaults(source_path.read_text(encoding="utf-8"))
    else:
        source_html = apply_section_defaults(str(source_html))

    renderer = WeasyPrintRenderer()
    request = RenderRequest(
        source=str(source_html),
        base_url=base_url,
        output=output,
        # Paged media is the one capability every document here depends on, so
        # it is declared hard: a renderer without it cannot produce a document.
        requirements=(CapabilityRequirement("paged_media", "hard", "paged document"),),
    )
    renderer.render(request)


def page_count_issue(name: str, count: int, min_pages: int, max_pages: int) -> str | None:
    expected = str(min_pages) if min_pages == max_pages else f"{min_pages}-{max_pages}"
    if count < min_pages:
        return f"page underflow: {count} pages (expected {expected})"
    if count > max_pages:
        hint = ""
        if "resume" in name and count == max_pages + 1:
            hint = '; add class="resume--dense" to <body> or tighten .proj-text line-height to 1.38'
        return f"page overflow: {count} pages (expected {expected}){hint}"
    return None



def geometry_ok(name: str, pdf: Path) -> bool:
    """Whether a built PDF keeps its text on the page and off other text.

    The last check every PDF target passes, after the page count: a document
    can have the right number of pages and still print a word past the edge of
    the paper, or underneath another word. The measurement reads the artifact,
    so a template that is right and content too long for it are told apart by
    the only thing that knows which happened.
    """
    import pdf_geometry

    report = pdf_geometry.measure(pdf)
    if report.error:
        print(f"ERROR: {name}: the PDF could not be measured ({report.error})")
        return False
    if report.defects:
        print(f"ERROR: {name}: {len(report.defects)} geometry defect(s) in the PDF")
        for defect in report.defects[:pdf_geometry.LISTED_DEFECTS]:
            print(f"  p{defect.page} {defect.kind}: {defect.text[:32]!r} {defect.detail}")
        rest = len(report.defects) - pdf_geometry.LISTED_DEFECTS
        if rest > 0:
            print(f"  ... and {rest} more")
        return False
    return True


class Publication:
    """An artifact on its way to being published.

    A build that is refused before it renders leaves nothing behind. One that is
    refused after it renders has to do the same, or the workspace is left
    holding a file that looks like a successful build. So the files are written
    to a staging directory beside their destination and moved there only when
    every gate has passed. A build that fails a gate, or raises, leaves what
    was published before exactly as it was.
    """

    def __init__(self, *targets: Path) -> None:
        self.targets = targets
        self.staging = Path(tempfile.mkdtemp(prefix=".folio-staging-", dir=targets[0].parent))

    def path(self, target: Path) -> Path:
        """Where to write `target` until the build has passed its gates."""
        return self.staging / target.name

    def publish(self) -> None:
        for target in self.targets:
            staged = self.staging / target.name
            if staged.exists():
                staged.replace(target)

    def __enter__(self) -> Publication:
        return self

    def __exit__(self, *exc: Any) -> None:
        shutil.rmtree(self.staging, ignore_errors=True)


SHOWCASE_DIR = ROOT / "references" / "fixtures" / "document" / "showcase"


def build_document_example(name: str, min_pages: int, max_pages: int) -> bool:
    """Build a document example from its showcase fixture, through the IR.

    The example a reader sees should be what the engine produces. Building it
    from the template instead showed the structure with its placeholders intact
    and never exercised the engine.
    """
    fixture_path = SHOWCASE_DIR / f"showcase-{name}.yaml"
    if not fixture_path.is_file():
        print(f"ERROR: {name}: no showcase fixture ({fixture_path.name})")
        return False

    EXAMPLES.mkdir(parents=True, exist_ok=True)
    out = EXAMPLES / f"{name}.pdf"
    # The document build writes its manifest beside the PDF, so the two are
    # published together.
    manifest = out.with_suffix(out.suffix + ".manifest.json")

    with Publication(out, manifest) as publication:
        pending = publication.path(out)
        try:
            fixture = _corpus.load_fixture(fixture_path)
            outcome = _document_build.build(fixture, pending)
        except Exception as exc:
            print(f"ERROR: {name}: build failed ({exc})")
            return False

        if outcome.error:
            print(f"ERROR: {name}: {outcome.error}")
            return False

        author = infer_author()
        set_pdf_metadata(pending, author=author)

        from pypdf import PdfReader

        n = len(PdfReader(str(pending)).pages)
        issue = page_count_issue(name, n, min_pages, max_pages)
        if issue:
            print(f"ERROR: {name}: {issue}")
            return False

        if not geometry_ok(name, pending):
            return False

        try:
            residue = placeholder_hits(pending)
        except RuntimeError as exc:
            print(f"ERROR: {name}: cannot read the built PDF ({exc})")
            return False
        if residue:
            print(f"ERROR: {name}: the PDF prints unfilled placeholder(s): {', '.join(residue)}")
            return False
        publication.publish()
    print(f"OK: {name}: {n} pages (from the IR, {outcome.filled} slot(s) filled)")
    return True


def build_html(name: str, source: str, min_pages: int, max_pages: int,
               src_dir: Path = TEMPLATES) -> bool:
    HTML, PdfReader, dep_error = _load_pdf_build_deps()
    if dep_error:
        print(f"ERROR: {dep_error}")
        return False

    src = src_dir / source
    if not src.exists():
        print(f"ERROR: {name}: source not found ({src})")
        return False

    EXAMPLES.mkdir(parents=True, exist_ok=True)
    out = EXAMPLES / f"{name}.pdf"

    with Publication(out) as publication:
        pending = publication.path(out)
        # weasyprint resolves @font-face relative to CWD. Run from the source dir
        # so fonts placed next to the HTML are found.
        try:
            if src_dir == DIAGRAMS:
                from drawing.output import apply_html_output_profile

                source_html = apply_html_output_profile(src.read_text(encoding="utf-8"), "page-preview")
                # A diagram belongs to no document type, so it takes the default
                # theme; the block carries the same alias names the template reads,
                # which is what makes one palette edit reach a diagram too.
                source_html = _inject_theme_colours(source_html)
                render_html_to_pdf(source_html, src.parent, pending)
            else:
                render_html_to_pdf(src, src.parent, pending)
        except Exception as exc:
            print(f"ERROR: {name}: render failed ({exc})")
            return False

        # Set PDF metadata (only replaces placeholders, preserves filled values)
        author = infer_author()
        set_pdf_metadata(pending, author=author)

        n = len(PdfReader(str(pending)).pages)
        issue = page_count_issue(name, n, min_pages, max_pages)
        if issue:
            print(f"ERROR: {name}: {issue}")
            return False

        if not geometry_ok(name, pending):
            return False
        publication.publish()
    print(f"OK: {name}: {n} pages")
    return True


def build_slides(name: str = "slides") -> bool:
    spec = PPTX_TARGETS.get(name)
    if spec is None:
        print(f"ERROR: {name}: unknown slides target")
        return False
    src = TEMPLATES / spec.source
    if not src.exists():
        print(f"ERROR: {name}: source not found ({src})")
        return False

    EXAMPLES.mkdir(parents=True, exist_ok=True)
    out = EXAMPLES / f"{name}.pptx"
    result = subprocess.run(
        [sys.executable, str(src)],
        cwd=str(src.parent),
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"ERROR: {name}: {result.stderr.strip() or 'script failed'}")
        return False
    # The script writes output.pptx in cwd; move to examples/ under our name.
    generated = src.parent / "output.pptx"
    if generated.exists():
        generated.replace(out)
        print(f"OK: {name}: generated {out.name}")
        return True
    print(f"ERROR: {name}: output.pptx not produced")
    return False


def _host_integration_sources() -> dict[str, dict[str, Any]]:
    global _HOST_INTEGRATION_RESULTS
    if _HOST_INTEGRATION_RESULTS is None:
        from drawing_host_integration import build_host_integration_sources

        _HOST_INTEGRATION_RESULTS = build_host_integration_sources(EXAMPLES / "drawing-hosts")
    return _HOST_INTEGRATION_RESULTS


def build_host_integration(name: str) -> bool:
    if name not in HOST_INTEGRATION_TARGETS:
        print(f"ERROR: {name}: unknown drawing host integration target")
        return False
    try:
        product = _host_integration_sources()[name]
        source = Path(product["path"])
        if product["kind"] == "pptx":
            target = EXAMPLES / f"{name}.pptx"
            with Publication(target) as publication:
                pending = publication.path(target)
                pending.write_bytes(source.read_bytes())
                count = _pptx_slide_count(pending)
                if count != int(product["slides"]):
                    raise ValueError(f"slide count {count} does not match {product['slides']}")
                publication.publish()
            print(f"OK: {name}: {count} slides")
            return True

        HTML, PdfReader, dep_error = _load_pdf_build_deps()
        if dep_error:
            raise RuntimeError(dep_error)
        target = EXAMPLES / f"{name}.pdf"
        with Publication(target) as publication:
            pending = publication.path(target)
            render_html_to_pdf(source, source.parent, pending)
            reader = PdfReader(str(pending))
            minimum, maximum = product["pages"]
            issue = page_count_issue(name, len(reader.pages), minimum, maximum)
            if issue:
                raise ValueError(issue)
            expected = (612.0, 792.0) if product["host"] == "letter-portrait" else (595.28, 841.89)
            for page in reader.pages:
                actual = (float(page.mediabox.width), float(page.mediabox.height))
                if any(abs(left - right) > 1 for left, right in zip(actual, expected)):
                    raise ValueError(f"page size {actual} does not match {expected}")
            if not geometry_ok(name, pending):
                return False
            set_pdf_metadata(pending, infer_author())
            publication.publish()
        print(f"OK: {name}: {len(reader.pages)} pages")
        return True
    except Exception as exc:
        print(f"ERROR: {name}: host integration failed ({exc})")
        return False


def build_diagram_artifact(name: str, *, refresh_showcase: bool = True) -> bool:
    config = DIAGRAM_ARTIFACT_TARGETS.get(name)
    if config is None:
        print(f"ERROR: {name}: unknown diagram artifact target")
        return False

    try:
        if "drawing" in config:
            from drawing.compiler import DEFAULT_COMPILER_REGISTRY
            from renderers.svg import render_svg

            payload = json.loads((ROOT / config["drawing"]).read_text(encoding="utf-8"))
            result = DEFAULT_COMPILER_REGISTRY.compile_payload(payload)
            svg = render_svg(result.scene, result.profile)
            spec = type("DrawingArtifact", (), {"title": result.plan.title})()
        elif "text" in config:
            text = (ROOT / config["text"]).read_text(encoding="utf-8")
            spec = plan_architecture_from_text(text, config["title"])
            svg = render_diagram_svg(spec)
        else:
            print(f"ERROR: {name}: target has no drawing or text source")
            return False

        GENERATED_DIAGRAM_SVG.mkdir(parents=True, exist_ok=True)
        GENERATED_DIAGRAM_PNG.mkdir(parents=True, exist_ok=True)
        GENERATED_DIAGRAM_PDF.mkdir(parents=True, exist_ok=True)

        svg_path = GENERATED_DIAGRAM_SVG / config["svg"]
        png_path = GENERATED_DIAGRAM_PNG / config["png"]
        pdf_path = GENERATED_DIAGRAM_PDF / config["pdf"]

        with Publication(svg_path, png_path, pdf_path) as publication:
            staged_svg = publication.path(svg_path)
            staged_png = publication.path(png_path)
            staged_pdf = publication.path(pdf_path)
            staged_svg.write_text(svg, encoding="utf-8")
            export_pdf, export_png = _load_diagram_exporters()
            export_png(staged_svg, staged_png)
            export_pdf(staged_svg, staged_pdf, spec.title)
            if not geometry_ok(name, staged_pdf):
                return False
            publication.publish()
        if refresh_showcase:
            _sync_diagram_showcase(config, png_path, pdf_path)
    except Exception as exc:
        print(f"ERROR: {name}: artifact build failed ({exc})")
        return False

    print(f"OK: {name}: generated {svg_path.name}, {png_path.name}, {pdf_path.name}")
    return True



def _default_theme_name() -> str:
    """The theme a generated static page is written in.

    A generated page bakes the default scheme's values, so it says so: the bake
    check reads the marker rather than guessing from the colours.
    """
    try:
        import style_resolver

        return style_resolver.default_theme_name() or "folio-classic-v1"
    except Exception:  # pragma: no cover - depends on the host layout
        return "folio-classic-v1"


def _showcase_demo_html(showcase: dict[str, str], generated_png_name: str) -> str:
    eyebrow = escape(showcase["eyebrow"])
    heading = escape(showcase["heading"])
    alt = escape(showcase["alt"])
    caption = escape(showcase["caption"])
    return f"""<!DOCTYPE html>
<!-- folio-theme: {_default_theme_name()} -->
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{heading} Demo</title>
<style>
  @font-face {{ font-family: "Source Serif 4"; src: url("../fonts/SourceSerif4Variable-Roman.ttf") format("truetype"); font-weight: 200 900; font-style: normal; }}
  :root {{
    --color-surface-page: #F6F0EA;
    --color-surface-card: #FBF7F3;
    --color-text-primary: #191514;
    --color-text-secondary: #5A4A43;
    --color-text-muted: #756A63;
    --color-accent-brand: #B83D2E;
  }}

  * {{ box-sizing: border-box; }}

  body {{
    margin: 0;
    padding: 32px 24px;
    background: var(--color-surface-page);
    color: var(--color-text-primary);
    font-family: "Source Serif 4", Charter, Georgia, serif;
  }}

  main {{
    max-width: 1000px;
    margin: 0 auto;
  }}

  .eyebrow {{
    margin: 0 0 8px;
    color: var(--color-text-muted);
    font-size: 12px;
    letter-spacing: 0.18em;
    text-transform: uppercase;
  }}

  h1 {{
    margin: 0 0 16px;
    font-size: 30px;
    font-weight: 500;
    line-height: 1.15;
  }}

  .frame {{
    padding: 20px;
    background: var(--color-surface-card);
    border: 1px solid #E6DACD;
  }}

  img {{
    display: block;
    width: 100%;
    height: auto;
  }}

  .caption {{
    margin: 14px 0 0;
    color: var(--color-text-secondary);
    font-size: 15px;
  }}
</style>
</head>
<body>
  <main>
    <p class="eyebrow">{eyebrow}</p>
    <h1>{heading}</h1>
    <div class="frame">
      <img src="../diagrams/generated/png/{escape(generated_png_name)}" alt="{alt}">
    </div>
    <p class="caption">{caption}</p>
  </main>
</body>
</html>"""


def _write_showcase_png(source_png: Path, target_png: Path) -> None:
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:
        raise RuntimeError("Pillow is required to build A4 showcase PNGs") from exc

    canvas_size = (1241, 1754)
    parchment = (246, 240, 234)
    ivory = (251, 247, 243)
    border = (230, 218, 205)
    pad_x = 88
    pad_top = 130
    frame_pad = 34
    frame_w = canvas_size[0] - pad_x * 2

    with Image.open(source_png) as image:
        image = image.convert("RGB")
        inner_w = frame_w - frame_pad * 2
        inner_h = int(inner_w * image.height / image.width)
        resized = ImageOps.contain(image, (inner_w, inner_h))

        frame_h = resized.height + frame_pad * 2
        frame_x = pad_x
        frame_y = pad_top
        image_x = frame_x + frame_pad + (inner_w - resized.width) // 2
        image_y = frame_y + frame_pad

        canvas = Image.new("RGB", canvas_size, parchment)
        frame = Image.new("RGB", (frame_w, frame_h), ivory)
        canvas.paste(frame, (frame_x, frame_y))

        # Draw a single warm hairline without relying on platform fonts.
        for x in range(frame_x, frame_x + frame_w):
            canvas.putpixel((x, frame_y), border)
            canvas.putpixel((x, frame_y + frame_h - 1), border)
        for y in range(frame_y, frame_y + frame_h):
            canvas.putpixel((frame_x, y), border)
            canvas.putpixel((frame_x + frame_w - 1, y), border)

        canvas.paste(resized, (image_x, image_y))
        target_png.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(target_png)


def _sync_diagram_showcase(config: dict[str, Any], png_path: Path, pdf_path: Path) -> None:
    showcase = config.get("showcase")
    if not showcase:
        return

    DEMOS.mkdir(parents=True, exist_ok=True)
    basename = showcase["basename"]
    demo_png = DEMOS / f"{basename}.png"
    demo_pdf = DEMOS / f"{basename}.pdf"
    demo_html = DEMOS / f"{basename}.html"

    _write_showcase_png(png_path, demo_png)
    demo_pdf.write_bytes(pdf_path.read_bytes())
    demo_html.write_text(_showcase_demo_html(showcase, config["png"]), encoding="utf-8")



def _inject_theme_colours(html: str) -> str:
    """Project the theme's colours into a diagram page.

    Returns the html unchanged when the projection layer is off or produces
    nothing, so a diagram can always be rendered.
    """
    try:
        import projection
    except Exception:  # pragma: no cover - depends on the host layout
        return html
    import os

    theme = (os.environ.get("FOLIO_THEME") or "").strip() or None
    try:
        block = projection.style_projection(None, None, theme)
    except Exception:  # pragma: no cover - a broken profile must not stop a build
        return html
    html = _retarget_literal_colours(html, theme)
    return projection.inject(html, block) if block and not block.empty else html


def _retarget_literal_colours(html: str, theme: str | None = None) -> str:
    """Move a pre-palette literal onto the selected scheme.

    The rule lives in `projection`, because the document templates need it too:
    their charts are drawn with literals the same way a diagram's are.
    """
    import projection

    return projection.retarget_literals(html, theme)


def build_all() -> int:
    failures = 0
    for name, spec in HTML_TARGETS.items():
        if not build_document_example(name, spec.min_pages, spec.max_pages):
            failures += 1
    for name, source in DIAGRAM_TARGETS.items():
        if not build_html(name, source, 1, 9999, src_dir=DIAGRAMS):
            failures += 1
    for name in DIAGRAM_ARTIFACT_TARGETS:
        # `refresh_showcase=False`: a full build does not rewrite the README
        # images. They are rendered with system fonts, so rewriting them turns
        # into an unexplainable diff in `assets/demos/`; a deliberate refresh
        # names the artifact target instead.
        if not build_diagram_artifact(name, refresh_showcase=False):
            failures += 1
    for name in PPTX_TARGETS:
        if not build_slides(name):
            failures += 1
    for name in HOST_INTEGRATION_TARGETS:
        if not build_host_integration(name):
            failures += 1
    return failures


def build_single(name: str) -> int:
    if name in HTML_TARGETS:
        spec = HTML_TARGETS[name]
        ok = build_document_example(name, spec.min_pages, spec.max_pages)
        if ok:
            show_fonts(EXAMPLES / f"{name}.pdf")
        return 0 if ok else 1
    if name in DIAGRAM_TARGETS:
        source = DIAGRAM_TARGETS[name]
        ok = build_html(name, source, 1, 9999, src_dir=DIAGRAMS)
        return 0 if ok else 1
    if name in DIAGRAM_ARTIFACT_TARGETS:
        return 0 if build_diagram_artifact(name) else 1
    if name in PPTX_TARGETS:
        return 0 if build_slides(name) else 1
    if name in HOST_INTEGRATION_TARGETS:
        return 0 if build_host_integration(name) else 1
    known = list(HTML_TARGETS) + list(DIAGRAM_TARGETS) + list(DIAGRAM_ARTIFACT_TARGETS) + list(PPTX_TARGETS) + list(HOST_INTEGRATION_TARGETS)
    print(f"ERROR: unknown target: {name}. Known: {', '.join(known)}")
    return 2


def show_fonts(pdf: Path) -> None:
    if not pdf.exists():
        return
    try:
        out = subprocess.run(["pdffonts", str(pdf)], capture_output=True, text=True, check=False)
        if out.returncode == 0:
            print("--- pdffonts ---")
            print(out.stdout.rstrip())
    except FileNotFoundError:
        pass  # pdffonts not installed; silent


# ------------------------- doctor -------------------------

def _doctor_import(label: str, module: str, package: str | None = None) -> tuple[bool, str | None]:
    install_name = package or module
    try:
        with open(os.devnull, "w") as devnull:
            saved_stdout_fd = os.dup(1)
            saved_stderr_fd = os.dup(2)
            try:
                os.dup2(devnull.fileno(), 1)
                os.dup2(devnull.fileno(), 2)
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    __import__(module)
            finally:
                os.dup2(saved_stdout_fd, 1)
                os.dup2(saved_stderr_fd, 2)
                os.close(saved_stdout_fd)
                os.close(saved_stderr_fd)
    except ImportError as exc:
        return False, f"ERROR: {label}: missing Python package ({exc}). Run: python3 -m pip install {install_name}"
    except OSError as exc:
        return False, f"ERROR: {label}: {exc}. {_dependency_fix_hint()}"
    return True, None


def _doctor_command(label: str, command: str, install_hint: str) -> tuple[bool, str | None]:
    if shutil.which(command):
        return True, None
    return False, f"ERROR: {label}: '{command}' not found. {install_hint}"


def _doctor_weasyprint() -> tuple[bool, str | None]:
    ok, native_message = _doctor_import("WeasyPrint", "weasyprint")
    if ok:
        return True, None

    fallback = ROOT / ".venv-weasy" / "bin" / "python"
    if not fallback.exists():
        return False, native_message
    result = subprocess.run(
        [str(fallback), "-c", "from weasyprint import HTML"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0:
        return True, None
    return False, native_message


def run_doctor() -> int:
    checks: list[tuple[str, bool, str | None]] = []

    ok, msg = _doctor_weasyprint()
    checks.append(("WeasyPrint", ok, msg))
    ok, msg = _doctor_import("pypdf", "pypdf")
    checks.append(("pypdf", ok, msg))
    ok, msg = _doctor_import("python-pptx", "pptx", "python-pptx")
    checks.append(("python-pptx", ok, msg))

    ok, msg = _doctor_command(
        "rsvg-convert",
        "rsvg-convert",
        "macOS: brew install librsvg; Debian/Ubuntu: sudo apt-get install -y librsvg2-bin",
    )
    checks.append(("rsvg-convert", ok, msg))
    ok, msg = _doctor_command(
        "pdftoppm",
        "pdftoppm",
        "macOS: brew install poppler; Debian/Ubuntu: sudo apt-get install -y poppler-utils",
    )
    checks.append(("pdftoppm", ok, msg))
    ok, msg = _doctor_command(
        "Node.js",
        "node",
        "Install Node.js to enable ELK diagram layout.",
    )
    checks.append(("Node.js", ok, msg))
    if elk_available():
        checks.append(("ELK diagram layout", True, None))
    else:
        checks.append((
            "ELK diagram layout",
            False,
            "ERROR: ELK diagram layout: missing node or scripts/vendor/elk.bundled.js.",
        ))

    card_fonts = [
        ROOT / "assets" / "fonts" / "HuiwenMincho-Regular.ttf",
        ROOT / "assets" / "fonts" / "CormorantGaramond-Variable.ttf",
    ]
    missing_card_fonts = [path.relative_to(ROOT) for path in card_fonts if not path.exists()]
    if missing_card_fonts:
        checks.append((
            "quote card fonts",
            False,
            "ERROR: quote card fonts: missing "
            + ", ".join(str(path) for path in missing_card_fonts)
            + ". Both faces ship with the project; restore them from the repository.",
        ))
    else:
        checks.append(("quote card fonts", True, None))

    required_fonts = [
        ROOT / "assets" / "fonts" / "LXGWWenKai-Regular.ttf",
        ROOT / "assets" / "fonts" / "LXGWWenKai-Medium.ttf",
    ]
    missing_fonts = [path.relative_to(ROOT) for path in required_fonts if not path.exists()]
    if missing_fonts:
        checks.append((
            "LXGW WenKai fonts",
            False,
            "ERROR: LXGW WenKai fonts: missing "
            + ", ".join(str(path) for path in missing_fonts)
            + ". Run the font recovery curl commands in SKILL.md before building Chinese PDFs.",
        ))
    else:
        checks.append(("LXGW WenKai fonts", True, None))

    failures = 0
    for label, ok, msg in checks:
        if ok:
            print(f"OK: {label}")
        else:
            failures += 1
            print(msg)

    return 0 if failures == 0 else 1


# ------------------------- sync -------------------------

ROOT_BLOCK = re.compile(r":root\s*\{([^}]*)\}", re.DOTALL)
CSS_VAR = re.compile(r"--([\w-]+)\s*:\s*([^;]+);")
PY_RGB = re.compile(
    r"^([A-Z][A-Z_]+)\s*=\s*RGBColor\(\s*0x([0-9a-fA-F]{2})\s*,"
    r"\s*0x([0-9a-fA-F]{2})\s*,\s*0x([0-9a-fA-F]{2})\s*\)",
    re.MULTILINE,
)
# Python const name -> tokens.json key. Only constants that mirror a CSS token.
PY_TOKEN_MAP = {
    "PARCHMENT": "--color-surface-page",
    "IVORY": "--color-surface-card",
    "BRAND": "--color-accent-brand",
    "NEAR_BLACK": "--color-text-primary",
    "DARK_WARM": "--color-text-warm",
    "OLIVE": "--color-text-secondary",
    "STONE": "--color-text-muted",
    "BORDER": "--color-border-default",
}


def sync_check(verbose: bool = False) -> int:
    if not TOKENS_FILE.exists():
        print(f"ERROR: tokens.json not found at {TOKENS_FILE.relative_to(ROOT)}")
        return 1

    try:
        canonical: dict[str, str] = json.loads(TOKENS_FILE.read_text())
    except json.JSONDecodeError as exc:
        print(f"ERROR: tokens.json is malformed: {exc}")
        return 1

    targets: list[Path] = list(TEMPLATES.glob("*.html"))
    if DIAGRAMS.exists():
        targets.extend(DIAGRAMS.glob("*.html"))
    py_targets: list[Path] = list(TEMPLATES.glob("*.py"))

    drift: list[tuple[str, str, str, str]] = []  # (file, token, expected, actual)

    for path in sorted(targets):
        text = path.read_text(encoding="utf-8", errors="replace")
        block_match = ROOT_BLOCK.search(text)
        if not block_match:
            if verbose:
                print(f"  (skip {path.name}: no :root block)")
            continue
        root_block = block_match.group(1)
        found: dict[str, str] = {
            m.group(1): m.group(2).strip()
            for m in CSS_VAR.finditer(root_block)
        }
        rel = path.relative_to(ROOT)
        for token, expected in canonical.items():
            name = token.lstrip("-")
            actual = found.get(name)
            # Only flag if the template defines the token but with a wrong value.
            # Templates that don't use a token don't need to define it.
            if actual is not None and actual.lower() != expected.lower():
                drift.append((str(rel), token, expected, actual))

    for path in sorted(py_targets):
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = path.relative_to(ROOT)
        for m in PY_RGB.finditer(text):
            name = m.group(1)
            token = PY_TOKEN_MAP.get(name)
            if token is None:
                continue
            expected = canonical.get(token)
            if expected is None:
                continue
            actual = f"#{m.group(2)}{m.group(3)}{m.group(4)}"
            if actual.lower() != expected.lower():
                drift.append((str(rel), token, expected, actual))

    if not drift:
        scanned = len(targets) + len(py_targets)
        print(f"OK: tokens in sync across {scanned} template(s)")
        return 0

    print(f"\n[token-drift] {len(drift)}")
    for file, token, expected, actual in drift:
        print(f"  {file}: {token} expected {expected}, got {actual}")

    return 1


# ------------------------- verify -------------------------

PLACEHOLDER = re.compile(r"\{\{[^}]+\}\}")

# Primary fonts expected in embedded PDF font names. English moved from
# Charter (host-provided) to the bundled Source Serif 4, so the check no longer
# depends on the build machine carrying a particular font.
CN_PRIMARY_FONTS = {"LXGWWenKai"}
EN_PRIMARY_FONTS = {"SourceSerif4", "Source Serif 4"}

FONT_MANIFEST = ROOT / "references" / "manifests" / "fonts-v1.yaml"


def load_font_manifest(path: Path | None = None) -> dict[str, Any]:
    """Read the font manifest.

    PyYAML is not a build dependency, so the small subset this file uses is
    parsed directly: `family:` entries, `acceptable_substitutes` grouped by
    `en:` / `zh:`, and `known_unsanctioned` family names. Anything else is
    ignored rather than guessed at.
    """
    manifest_path = path or FONT_MANIFEST
    if not manifest_path.is_file():
        return {}

    text = manifest_path.read_text(encoding="utf-8")
    section = ""
    nested = ""
    lang = "en"
    families: list[str] = []
    acceptable: dict[str, list[str]] = {"en": [], "zh": [], "diagram": []}
    unsanctioned: list[str] = []

    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        stripped = line.strip()

        if indent == 0 and stripped.endswith(":"):
            section, nested = stripped[:-1], ""
            continue
        if indent == 2 and stripped.endswith(":") and not stripped.startswith("- "):
            nested = stripped[:-1]
            continue

        if section == "fonts" and stripped.startswith("family:"):
            families.append(stripped.split(":", 1)[1].strip().strip('"'))
        elif section == "fallback_policy" and nested == "acceptable_substitutes":
            if stripped in {"en:", "zh:", "diagram:"}:
                lang = stripped[:-1]
            elif stripped.startswith("- "):
                acceptable.setdefault(lang, []).append(stripped[2:].strip().strip('"'))
        elif section == "fallback_policy" and nested == "known_unsanctioned":
            if stripped.startswith("- family:"):
                unsanctioned.append(stripped.split(":", 1)[1].strip().strip('"'))
            elif stripped.startswith("family:"):
                unsanctioned.append(stripped.split(":", 1)[1].strip().strip('"'))

    return {
        "families": families,
        "acceptable_substitutes": acceptable,
        "known_unsanctioned": unsanctioned,
    }


def _manifest_font_patterns(manifest: dict[str, Any], group: str | None = None) -> set[str]:
    patterns: set[str] = set()
    for family in manifest.get("families", []):
        for part in str(family).split(","):
            name = part.strip()
            if name:
                patterns.add(name)
    substitutes = manifest.get("acceptable_substitutes", {})
    if group is None:
        for items in substitutes.values():
            patterns.update(str(item).strip() for item in items if str(item).strip())
    else:
        patterns.update(str(item).strip() for item in substitutes.get(group, []) if str(item).strip())
    return patterns


def find_unsanctioned_fonts(
    embedded: set[str],
    manifest: dict[str, Any],
    group: str | None = None,
) -> list[str]:
    """Embedded fonts that neither the manifest nor its approved fallbacks name.

    A font here means the design's declared stack was exhausted and something
    unchosen was substituted. Registered known defects are reported too: they
    are debt to burn down, not an exemption, so they stay visible in the gate
    output while remaining distinguishable from a freshly introduced
    substitution.
    """
    patterns = _manifest_font_patterns(manifest, group=group)
    if not patterns:
        return []
    out = []
    for font in sorted(embedded):
        subsetless = font.split("+", 1)[-1]
        if _font_name_contains(subsetless, patterns):
            continue
        out.append(subsetless)
    return out


def known_unsanctioned_fonts(
    embedded: set[str],
    manifest: dict[str, Any],
    group: str | None = None,
) -> list[str]:
    """Subset of `find_unsanctioned_fonts` already registered as known debt."""
    registered = set(manifest.get("known_unsanctioned", []))
    if not registered:
        return []
    return [
        font for font in find_unsanctioned_fonts(embedded, manifest, group=group)
        if font.split("+", 1)[-1] in registered
    ]


def _font_name_contains(font_name: str, expected: set[str]) -> bool:
    """Match embedded PDF font names after subsetting and separator changes."""
    subsetless = font_name.split("+", 1)[-1]
    normalized = re.sub(r"[^a-z0-9]+", "", subsetless.lower())
    return any(
        re.sub(r"[^a-z0-9]+", "", item.lower()) in normalized
        for item in expected
    )


def _pdf_font_names(pdf_path: Path) -> set[str]:
    def _resolve_pdf_obj(obj):
        if obj is None:
            return None
        try:
            return obj.get_object() if hasattr(obj, "get_object") else obj
        except Exception:
            return obj

    try:
        from pypdf import PdfReader
        reader = PdfReader(str(pdf_path))
        fonts: set[str] = set()
        for page in reader.pages:
            resources = _resolve_pdf_obj(page.get("/Resources"))
            if resources is None or not hasattr(resources, "get"):
                continue
            font_dict = _resolve_pdf_obj(resources.get("/Font"))
            if font_dict is None or not hasattr(font_dict, "values"):
                continue
            for obj in font_dict.values():
                resolved = _resolve_pdf_obj(obj)
                if resolved is None or not hasattr(resolved, "get"):
                    continue
                base = resolved.get("/BaseFont")
                if base:
                    fonts.add(str(base).lstrip("/"))
        return fonts
    except Exception as exc:
        print(f"  WARN: could not read font names from PDF: {exc}")
        return set()


def _check_font_sources(html_path: Path) -> list[str]:
    """Return list of local @font-face src files that are missing on disk."""
    text = html_path.read_text(encoding="utf-8", errors="replace")
    missing: list[str] = []
    for block in re.findall(r"@font-face\s*\{[^}]*\}", text, flags=re.IGNORECASE | re.DOTALL):
        for url in re.findall(r"""url\(["']?([^"')]+)["']?\)""", block):
            if url.startswith(("http://", "https://", "data:")):
                continue
            resolved = (html_path.parent / url).resolve()
            if not resolved.exists():
                missing.append(url)
    return missing


def verify_target(name: str, source: str, min_pages: int, max_pages: int, src_dir: Path) -> list[str]:
    issues: list[str] = []
    src = src_dir / source
    if not src.exists():
        issues.append(f"source not found: {src}")
        return issues

    HTML, PdfReader, dep_error = _load_pdf_build_deps()
    if dep_error:
        issues.append(dep_error)
        return issues

    # Verification renders into a scratch directory. Writing to `assets/examples`
    # would make the check modify the workspace it is checking, and a run that
    # changes its own inputs cannot answer whether a change is safe.
    scratch = Path(tempfile.mkdtemp(prefix="folio-verify-"))
    out = scratch / f"{name}.pdf"

    # Warn about missing local font files before rendering
    missing_fonts = _check_font_sources(src)
    for mf in missing_fonts:
        print(f"  [FONT MISS] {name}: {mf} not found — render will fall back to Source Han Serif SC → Noto Serif CJK SC → Songti SC → Georgia")

    try:
        if src_dir == DIAGRAMS:
            from drawing.output import apply_html_output_profile

            source_html = apply_html_output_profile(src.read_text(encoding="utf-8"), "page-preview")
            render_html_to_pdf(source_html, src.parent, out)
        else:
            render_html_to_pdf(src, src.parent, out)
    except Exception as exc:
        issues.append(f"render failed: {exc}")
        return issues

    # Set PDF metadata (only replaces placeholders, preserves filled values)
    author = infer_author()
    set_pdf_metadata(out, author=author)

    # page count check
    n = len(PdfReader(str(out)).pages)
    issue = page_count_issue(name, n, min_pages, max_pages)
    if issue:
        issues.append(issue)

    # font check
    embedded = _pdf_font_names(out)
    # A recognizable font is one this project knows: a family it ships, or a
    # host face the stacks name as a fallback. The shipped ones count because
    # the file is in the tree -- that is a stronger guarantee than a system
    # face, not a weaker one.
    fallback_present = any(
        _font_name_contains(
            font,
            {
                # Shipped in assets/fonts/
                "Source Serif 4", "JetBrains Mono", "LXGW WenKai", "LXGWWenKai",
                # Named as fallbacks by the stacks
                "Georgia", "Palatino", "SourceHan", "Noto", "Charter", "Songti",
            },
        )
        for font in embedded
    )

    # Diagram templates are language-neutral and often rely on fallback stacks,
    # so only enforce that at least one recognizable serif/sans fallback exists.
    is_diagram = src_dir == DIAGRAMS

    # Fonts no declared stack names. Reported separately from the primary-font
    # check so a substitution stays visible even when a recognizable font is
    # present. Diagrams are judged against their own group: a Latin serif stack
    # resolved on a host that lacks Charter is expected, not a document defect.
    manifest = load_font_manifest()
    group = "diagram" if is_diagram else ("en" if name.endswith("-en") else "zh")
    unsanctioned = find_unsanctioned_fonts(embedded, manifest, group=group)
    if unsanctioned:
        known = set(known_unsanctioned_fonts(embedded, manifest, group=group))
        for font in unsanctioned:
            if font in known:
                issues.append(f"registered font substitution in {out.name}: {font}")
            else:
                issues.append(f"unapproved font substitution in {out.name}: {font}")

    if is_diagram:
        issues.extend(validate_diagram_html(src))
        if not fallback_present:
            issues.append(f"no recognizable font embedded in {out.name}")
        return issues

    is_en = name.endswith("-en")
    expected = EN_PRIMARY_FONTS if is_en else CN_PRIMARY_FONTS
    if not any(_font_name_contains(font_name, expected) for font_name in embedded):
        primary = next(iter(expected))
        if not fallback_present:
            issues.append(f"no recognizable font embedded in {out.name}")
        else:
            issues.append(f"primary font ({primary}) not embedded; using fallback")

    return issues


def _pptx_slide_count(pptx_path: Path) -> int:
    from xml.etree import ElementTree
    from zipfile import ZipFile

    ns = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main"}
    with ZipFile(pptx_path) as archive:
        root = ElementTree.fromstring(archive.read("ppt/presentation.xml"))
    slide_list = root.find("p:sldIdLst", ns)
    return 0 if slide_list is None else len(list(slide_list))


def verify_slides_target(name: str) -> list[str]:
    spec = PPTX_TARGETS.get(name)
    if spec is None:
        return ["slides target not found"]
    if not build_slides(name):
        return ["slides build failed"]
    out = EXAMPLES / f"{name}.pptx"
    if not out.exists():
        return ["slides output not found"]
    count = _pptx_slide_count(out)
    issue = page_count_issue(name, count, spec.min_pages, spec.max_pages)
    return [issue] if issue else []


def _tracked_status() -> str:
    """The tracked-file status, used to prove a check wrote nothing.

    Untracked files are excluded on purpose: a check may leave a temporary
    directory behind, and failing on that would train people to ignore the
    guard.
    """
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=ROOT, capture_output=True, text=True, check=False, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout or ""


def verify_diagram_artifact(name: str) -> list[str]:
    """Check an artifact's outputs exist and are non-empty.

    Verification reads. Rebuilding here would rewrite `assets/demos/`, so the
    check would repair whatever it was asked to detect.
    """
    config = DIAGRAM_ARTIFACT_TARGETS.get(name)
    if not config:
        return [f"{name}: no artifact configuration"]

    # The outputs are named per format in the target's own configuration, so the
    # check reads those names rather than guessing from the target id.
    issues: list[str] = []
    # Diagram artifacts land in `assets/diagrams/generated/`, one directory per
    # format, which is where the build writes them.
    locations = {
        "svg": GENERATED_DIAGRAM_SVG,
        "png": GENERATED_DIAGRAM_PNG,
        "pdf": GENERATED_DIAGRAM_PDF,
    }
    for suffix, directory in locations.items():
        filename = config.get(suffix)
        if not filename:
            continue
        path = directory / filename
        if not path.is_file():
            issues.append(f"{path.relative_to(ROOT)} is missing; run build.py to generate it")
        elif path.stat().st_size == 0:
            issues.append(f"{path.relative_to(ROOT)} is empty")
    return issues


def verify_host_integration(name: str) -> list[str]:
    """Check a host integration's outputs exist.

    The same rule: this reports what is there rather than producing it.
    """
    issues: list[str] = []
    for candidate in sorted(EXAMPLES.glob(f"{name}.*")):
        if candidate.stat().st_size == 0:
            issues.append(f"{candidate.relative_to(ROOT)} is empty")
    if not list(EXAMPLES.glob(f"{name}.*")):
        issues.append(f"{name}: no output found; run build.py to generate it")
    return issues


def verify_all(target: str | None = None) -> int:
    """Verify the build, without writing to the workspace.

    What is checked is the page count and the fonts of what each target
    renders. Geometry and unfilled slots are not, because a template render is
    not a document: its slots are wider than the content that fills them, and a
    slot past the page edge is not a word a reader loses. Those two are judged
    on the finished document by the build.

    The status before the run is compared with the status after it. A
    difference means verification changed tracked files, which makes the result
    unusable as evidence that a change is safe.
    """
    workspace_before = _tracked_status()

    targets_to_run: dict[str, tuple[str, str, int, int, Path] | None] = {}
    if target:
        if target in HTML_TARGETS:
            spec = HTML_TARGETS[target]
            targets_to_run[target] = ("html", spec.source, spec.min_pages, spec.max_pages, TEMPLATES)
        elif target in DIAGRAM_TARGETS:
            targets_to_run[target] = ("diagram", DIAGRAM_TARGETS[target], 1, 9999, DIAGRAMS)
        elif target in DIAGRAM_ARTIFACT_TARGETS:
            targets_to_run[target] = ("artifact", "", 1, 1, ROOT)
        elif target in PPTX_TARGETS:
            targets_to_run[target] = None
        elif target in HOST_INTEGRATION_TARGETS:
            targets_to_run[target] = ("host", "", 1, 1, ROOT)
        else:
            print(f"ERROR: unknown target: {target}")
            return 2
    else:
        for name, spec in HTML_TARGETS.items():
            targets_to_run[name] = ("html", spec.source, spec.min_pages, spec.max_pages, TEMPLATES)
        for name, src in DIAGRAM_TARGETS.items():
            targets_to_run[name] = ("diagram", src, 1, 9999, DIAGRAMS)
        for name in DIAGRAM_ARTIFACT_TARGETS:
            targets_to_run[name] = ("artifact", "", 1, 1, ROOT)
        for name in PPTX_TARGETS:
            targets_to_run[name] = None
        for name in HOST_INTEGRATION_TARGETS:
            targets_to_run[name] = ("host", "", 1, 1, ROOT)

    failures = 0
    rows: list[tuple[str, str]] = []
    for name, config in targets_to_run.items():
        if config is None:
            issues = verify_slides_target(name)
        else:
            target_kind, source, min_pages, max_pages, src_dir = config
            if target_kind == "artifact":
                issues = verify_diagram_artifact(name)
            elif target_kind == "host":
                issues = verify_host_integration(name)
            else:
                issues = verify_target(name, source, min_pages, max_pages, src_dir)
        if issues:
            rows.append((f"ERROR: {name}", "; ".join(issues)))
            failures += 1
        else:
            rows.append((f"OK: {name}", "ok"))

    for status, detail in rows:
        print(f"{status}: {detail}")

    # Verification is only evidence if it left the workspace alone.
    workspace_after = _tracked_status()
    if workspace_after != workspace_before:
        before_lines = set(workspace_before.splitlines())
        after_lines = set(workspace_after.splitlines())
        touched = sorted(after_lines - before_lines)
        print("")
        print("ERROR: verification changed tracked files")
        for line in touched[:10]:
            print(f"  {line}")
        print("")
        print("  A check that modifies the workspace cannot show that a change is safe.")
        print("  Rendering belongs to `build.py`, not to `--verify`.")
        failures += 1

    return 0 if failures == 0 else 1


def published_artifacts() -> list[Path]:
    """Every artifact that ships filled, so any `{{...}}` left inside is a real defect.

    `assets/templates/` and `assets/diagrams/` are deliberately excluded: those are the
    authoring sources whose placeholders are the product. The built document examples are
    included when they exist, because a PDF that prints a slot is the defect this scan
    exists for; a clean checkout has none of them and scans the HTML alone.
    """
    candidates = [
        ROOT / "index.html",
        ROOT / "index-zh.html",
        ROOT / "index-en.html",
        *sorted(DEMOS.glob("*.html")),
        *sorted((ROOT / "references" / "fixtures" / "hosting").glob("*.html")),
        *sorted((EXAMPLES / "drawing-hosts").glob("*.html")),
        *(EXAMPLES / f"{name}.pdf" for name in HTML_TARGETS),
    ]
    return [path for path in candidates if path.is_file()]


def _pdf_text(pdf: Path) -> str:
    """The text a PDF shows, read with Poppler.

    The output is decoded here rather than by the subprocess: a document may
    carry glyphs Poppler cannot map back to UTF-8, and a scan that crashed on
    one of them would be a scan that never ran on that document.
    """
    env = dict(os.environ)
    env.setdefault("XDG_CACHE_HOME", tempfile.gettempdir())
    try:
        result = subprocess.run(
            ["pdftotext", "-layout", str(pdf), "-"],
            capture_output=True, check=False, timeout=60, env=env,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"pdftotext unavailable: {exc}") from exc
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError(detail[-1] if detail else "pdftotext failed")
    return result.stdout.decode("utf-8", "replace")


def placeholder_hits(path: Path) -> list[str]:
    """The slots an artifact still shows, and the notes an HTML source still carries.

    HTML is read as source with its comments removed: a comment is not rendered,
    so a placeholder inside one never reaches a page, and usage notes mention
    `{{VAR}}` by name. A note to the template's author is scanned for there too,
    because the source is where an author leaves one.

    A PDF is read as the text a reader sees, which is the only thing that
    matters for it. A slot that a line break split between its braces is
    rejoined first, because the reader sees the slot, not the break. A
    bracketed phrase on a finished page is not a note -- it is something the
    author wrote -- so there only a printed slot counts.
    """
    if path.suffix.lower() == ".pdf":
        text = _pdf_text(path)
        text = re.sub(r"\{\s*\{", "{{", text)
        text = re.sub(r"\}\s*\}", "}}", text)
        return [re.sub(r"\s+", " ", hit) for hit in PLACEHOLDER.findall(text)]
    text = path.read_text(encoding="utf-8", errors="replace")
    scannable = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    hits = list(PLACEHOLDER.findall(scannable))
    notes = [
        note for note in BRACKET_NOTE.findall(scannable)
        if any(word in note.lower() for word in NOTE_WORDS)
    ]
    return list(dict.fromkeys(hits + notes))


def check_placeholders(paths: list[str]) -> int:
    """Scan the published artifacts, or the paths given, for slots and author notes.

    The default set is the HTML that ships plus the built document examples,
    and it has to hold at least one PDF. `assets/examples/` is ignored by git,
    so a clean checkout has none until something builds one, and a scan that
    read no document would pass having measured nothing.
    """
    if not paths:
        found = published_artifacts()
        if not found:
            print("ERROR: no published artifacts found to scan")
            return 2
        if not any(path.suffix.lower() == ".pdf" for path in found):
            print("ERROR: no built document among the published artifacts to scan")
            print("  The scan reads the built examples as well as the HTML, and a clean")
            print("  checkout has none. Build one first: python scripts/build.py one-pager")
            return 2
        paths = [str(path.relative_to(ROOT)) for path in found]

    failures = 0
    for raw in paths:
        path = Path(raw)
        if not path.is_absolute():
            path = ROOT / path
        if not path.exists():
            print(f"ERROR: {raw}: file not found")
            failures += 1
            continue
        try:
            hits = placeholder_hits(path)
        except RuntimeError as exc:
            print(f"ERROR: {raw}: cannot read the artifact ({exc})")
            failures += 1
            continue
        rel = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        if hits:
            print(f"ERROR: {rel}: unfilled placeholder(s): {', '.join(hits)}")
            failures += 1
        else:
            print(f"OK: {rel}: no placeholders")

    if failures == 0:
        pdfs = sum(1 for raw in paths if Path(raw).suffix.lower() == ".pdf")
        print(f"OK: {len(paths)} artifact(s) scanned, {pdfs} of them PDF(s)")
    return 0 if failures == 0 else 1


# A note to the template's author, left in the source markup. It reaches a page
# when nothing replaces it, so an HTML source is scanned for it the way it is
# scanned for a `{{}}` slot. A built PDF is not: a bracketed phrase in finished
# text is the author's prose, and reading it as a note refuses a document for
# what it says.
BRACKET_NOTE = re.compile(r"\[[^\]\n]{15,140}\]")
NOTE_WORDS = ("placeholder", "占位", "replace with", "替换为", "compiled by the drawing dsl")


# ------------------------- orphan check -------------------------

CJK_RANGE = re.compile(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]")
PLACEHOLDER_MARK = re.compile(r"\{\{|\}\}")


def _pdf_text_lines(page: Any) -> list[dict[str, Any]]:
    """Collect device-space text lines from one page: x, y, font size, text."""
    lines: list[dict[str, Any]] = []

    def visitor(text: str, cm: list[float], tm: list[float], font_dict: Any, font_size: float) -> None:
        stripped = text.strip()
        if not stripped:
            return
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        scale = abs(cm[3]) or 1.0
        lines.append(
            {
                "x": round(x, 1),
                "y": round(y, 1),
                "size": round(abs(font_size) * scale, 2),
                "text": stripped,
            }
        )

    page.extract_text(visitor_text=visitor)
    return lines


def _pdf_paragraphs(lines: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Group lines into paragraphs by shared left edge and font size.

    Grouping on the left edge keeps interleaved columns and embedded diagram
    labels from merging into one false paragraph.
    """
    columns: dict[tuple[int, float], list[dict[str, Any]]] = {}
    for line in lines:
        key = (round(line["x"] / 2.0), round(line["size"] * 2) / 2)
        columns.setdefault(key, []).append(line)

    paragraphs: list[list[dict[str, Any]]] = []
    for column in columns.values():
        column.sort(key=lambda item: -item["y"])
        current = [column[0]]
        for line in column[1:]:
            gap = current[-1]["y"] - line["y"]
            if 0 < gap <= current[-1]["size"] * 2.2:
                current.append(line)
            else:
                paragraphs.append(current)
                current = [line]
        paragraphs.append(current)
    return paragraphs


def _orphan_line(paragraph: list[dict[str, Any]]) -> str | None:
    """Return the trailing line when it reads as an orphan, else None."""
    if len(paragraph) < 2:
        return None
    if any(PLACEHOLDER_MARK.search(line["text"]) for line in paragraph):
        return None  # unfilled template slots are not real orphans

    last = paragraph[-1]["text"]
    body = [line["text"] for line in paragraph[:-1]]

    if not any(char.isalnum() for char in last):
        return None  # a list marker or a rule, not a line of prose

    letters = [char for char in " ".join([*body, last]) if char.isalpha()]
    if letters and all(char.isupper() for char in letters):
        return None  # a display heading; its two-line break is deliberate

    if CJK_RANGE.search(last):
        # CJK has no word spacing; compare character count against the block.
        widest = max(len(text) for text in body)
        if widest < 12:
            return None
        return last if len(last) <= max(2, int(widest * 0.25)) else None

    widest_words = max(len(text.split()) for text in body)
    if widest_words < 6:
        return None  # short labels, list markers, and table cells
    return last if len(last.split()) <= 2 and len(last) < 15 else None


def check_orphans(paths: list[str]) -> int:
    """Scan PDFs for paragraphs whose last line reads as an orphan."""
    try:
        from pypdf import PdfReader
    except ImportError:
        print("ERROR: pypdf required: pip install pypdf --break-system-packages")
        return 2

    if not paths:
        # Default: scan all example PDFs
        if EXAMPLES.exists():
            paths = [str(p) for p in sorted(EXAMPLES.glob("*.pdf"))]
        if not paths:
            print("ERROR: no PDF files to scan")
            return 2

    total = 0
    missing = 0
    for raw in paths:
        path = Path(raw)
        if not path.exists():
            print(f"ERROR: {raw}: not found")
            missing += 1
            continue
        rel = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        reader = PdfReader(str(path))
        for page_num, page in enumerate(reader.pages, start=1):
            for paragraph in _pdf_paragraphs(_pdf_text_lines(page)):
                last = _orphan_line(paragraph)
                if last is None:
                    continue
                total += 1
                print(f"  {rel} p{page_num}: orphan: \"{last}\" ({len(last)} chars)")

    if missing:
        return 2
    if total == 0:
        print(f"OK: no orphans found across {len(paths)} PDF(s)")
        return 0

    print(f"\n{total} orphan(s) found across {len(paths)} PDF(s)")
    return 1


# ------------------------- check -------------------------

RGBA_BG_DIRECT = re.compile(r"background(?:-color)?\s*:\s*[^;]*rgba\s*\(", re.IGNORECASE)
RGBA_VAR_DEF = re.compile(r"--([\w-]+)\s*:\s*[^;]*rgba\s*\(", re.IGNORECASE)
BG_VAR_USE = re.compile(r"background(?:-color)?\s*:\s*[^;]*var\s*\(\s*--([\w-]+)", re.IGNORECASE)
RGBA_BORDER_DIRECT = re.compile(r"border(?:-\w+)?\s*:\s*[^;]*rgba\s*\(", re.IGNORECASE)
BORDER_VAR_USE = re.compile(r"border(?:-\w+)?\s*:\s*[^;]*var\s*\(\s*--([\w-]+)", re.IGNORECASE)
LINE_HEIGHT_LOOSE = re.compile(r"line-height\s*:\s*1\.[6-9]\d*", re.IGNORECASE)
UNICODE_ARROW = re.compile(r"→")  # U+2192; should not appear in EN template body
HEX_ANY = re.compile(r"#[0-9a-fA-F]{3,6}\b")
SVG_MARKER = re.compile(r"<marker\b|marker-(?:start|mid|end)\s*=", re.IGNORECASE)
SVG_MARKER_ORIENT = re.compile(r"orient\s*=\s*['\"]auto", re.IGNORECASE)
ITALIC_STYLE = re.compile(r"font-style\s*[:=]\s*['\"]?italic", re.IGNORECASE)
# Thin closed border: border shorthand (not single-side) with sub-1pt width — pitfall #2
THIN_CLOSED_BORDER = re.compile(
    r"border(?!-(?:left|right|top|bottom))\s*:\s*[^;]*0\.\d+pt",
    re.IGNORECASE,
)
BORDER_RADIUS_PROP = re.compile(r"border-radius\s*:", re.IGNORECASE)


@dataclass
class Finding:
    file: Path
    line: int
    rule: str
    excerpt: str


def scan_file(path: Path) -> list[Finding]:
    findings: list[Finding] = []
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()

    # Pass 1: collect variable names that hold rgba(...) so the tag-background
    # bug can be detected through one level of indirection.
    rgba_vars: set[str] = set()
    for raw in lines:
        m = RGBA_VAR_DEF.search(raw)
        if m:
            rgba_vars.add(m.group(1))

    is_en = path.name.endswith("-en.html")

    # Pass 2: per-line rule checks
    for i, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("//") or line.startswith("#"):
            continue

        if RGBA_BG_DIRECT.search(raw):
            findings.append(Finding(path, i, "rgba-background",
                                    "rgba() used directly on background (tag double-rectangle bug)"))

        bg_var = BG_VAR_USE.search(raw)
        if bg_var and bg_var.group(1) in rgba_vars:
            findings.append(Finding(path, i, "rgba-background",
                                    f"background: var(--{bg_var.group(1)}) resolves to rgba() (tag double-rectangle bug)"))

        if RGBA_BORDER_DIRECT.search(raw):
            findings.append(Finding(path, i, "rgba-border",
                                    "rgba() used on border (violates solid-color invariant)"))

        border_var = BORDER_VAR_USE.search(raw)
        if border_var and border_var.group(1) in rgba_vars:
            findings.append(Finding(path, i, "rgba-border",
                                    f"border: var(--{border_var.group(1)}) resolves to rgba() (solid-color invariant)"))

        if is_en and UNICODE_ARROW.search(raw):
            # skip CSS comment lines (/* ... */) and the arrow-in-CSS-content patterns
            stripped = raw.lstrip()
            if not stripped.startswith("/*") and not stripped.startswith("*") and "content:" not in raw:
                findings.append(Finding(path, i, "arrow-unicode-in-en",
                                        "→ (U+2192) in English template; use 'to' or '->' per patterns §2"))

        m = LINE_HEIGHT_LOOSE.search(raw)
        if m:
            findings.append(Finding(path, i, "line-height-too-loose",
                                    f"{m.group(0)} exceeds 1.55 ceiling"))

        for hex_match in HEX_ANY.finditer(raw):
            h = hex_match.group(0).lower()
            if h in COOL_GRAY_BLOCKLIST:
                findings.append(Finding(path, i, "cool-gray",
                                        f"{h} is a cool / neutral gray, use warm undertone"))

        if path.parent == DIAGRAMS and SVG_MARKER.search(raw):
            findings.append(Finding(path, i, "svg-marker-arrow",
                                    "SVG marker arrows are not reliable in WeasyPrint; draw manual chevrons"))

        if path.parent == DIAGRAMS and SVG_MARKER_ORIENT.search(raw):
            findings.append(Finding(path, i, "svg-marker-orient-auto",
                                    "orient=\"auto\" is ignored by WeasyPrint; draw manual chevrons"))

        if ITALIC_STYLE.search(raw):
            findings.append(Finding(path, i, "font-style-italic",
                                    "italic is forbidden in Folio templates and demos"))

    # Pass 3: thin-border-radius block scan (pitfall #2 double-ring).
    # For each thin closed border line, scan backward to the block open and
    # forward to the block close, checking for border-radius in the same block.
    for i, raw in enumerate(lines):
        if not THIN_CLOSED_BORDER.search(raw):
            continue
        if "skip-thin-border-radius" in raw:
            continue
        found = False
        # Scan backward; stop at { or } (entering/leaving a block).
        for j in range(i - 1, max(0, i - 6) - 1, -1):
            if "{" in lines[j] or "}" in lines[j]:
                break
            if BORDER_RADIUS_PROP.search(lines[j]):
                found = True
                break
        # Scan forward; stop at } (leaving the block).
        if not found:
            for j in range(i + 1, min(len(lines), i + 6)):
                if "}" in lines[j]:
                    break
                if BORDER_RADIUS_PROP.search(lines[j]):
                    found = True
                    break
        if found:
            findings.append(Finding(path, i + 1, "thin-border-radius",
                "thin border (<1pt) with border-radius -- pitfall #2 double-ring risk"))
    return findings


def check_all(verbose: bool) -> int:
    targets: list[Path] = []
    for p in TEMPLATES.glob("*.html"):
        targets.append(p)
    for p in TEMPLATES.glob("*.py"):
        targets.append(p)
    if DIAGRAMS.exists():
        for p in DIAGRAMS.glob("*.html"):
            targets.append(p)

    findings: list[Finding] = []
    for p in sorted(targets):
        file_findings = scan_file(p)
        if p.parent == DIAGRAMS:
            file_findings.extend(
                Finding(p, 1, "diagram-geometry", issue)
                for issue in validate_diagram_html(p)
            )
        findings.extend(file_findings)
        if verbose:
            print(f"scanned {p.relative_to(ROOT)}: {len(file_findings)} finding(s)")

    if not findings:
        print(f"OK: no violations across {len(targets)} templates")
        return 0

    by_rule: dict[str, list[Finding]] = {}
    for f in findings:
        by_rule.setdefault(f.rule, []).append(f)

    print(f"ERROR: {len(findings)} violation(s) across {len({f.file for f in findings})} file(s)")
    for rule, items in by_rule.items():
        print(f"\n[{rule}] {len(items)}")
        for f in items:
            rel = f.file.relative_to(ROOT)
            print(f"  {rel}:{f.line}  {f.excerpt}")
    return 1


# ------------------------- rhythm check -------------------------

# Homepage diagram miniatures share one viewBox across index.html / index-zh.html.
MINI_SVG = re.compile(r'<svg viewBox="0 0 280 160".*?</svg>', re.DOTALL)
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
SVG_TEXT_BODY = re.compile(r"(<text\b[^>]*>).*?(</text>)", re.DOTALL)
WHITESPACE_RUN = re.compile(r"\s+")


def _mini_svg_geometry(block: str) -> str:
    """Reduce one miniature to comparable geometry.

    HTML comments and <text> bodies are dropped: comment wording and label
    copy are localized, every drawn primitive is not.
    """
    stripped = HTML_COMMENT.sub("", block)
    stripped = SVG_TEXT_BODY.sub(r"\1\2", stripped)
    return WHITESPACE_RUN.sub(" ", stripped).strip()


def _mini_svg_labels(block: str) -> int:
    return len(SVG_TEXT_BODY.findall(HTML_COMMENT.sub("", block)))


def check_index_parity(verbose: bool = False) -> int:
    """Compare homepage diagram miniatures across index.html and index-zh.html.

    Pitfall #8: a visual fix to assets/diagrams/*.html must land in both
    homepage variants. Geometry has to match byte for byte, label copy may
    differ because it is translated.
    """
    pages = [ROOT / "index.html", ROOT / "index-zh.html"]
    missing = [page for page in pages if not page.exists()]
    if missing:
        for page in missing:
            print(f"ERROR: {page.name}: not found")
        return 2

    blocks = [MINI_SVG.findall(page.read_text(encoding="utf-8")) for page in pages]
    if len(blocks[0]) != len(blocks[1]):
        print(
            f"ERROR: miniature count differs: index.html has {len(blocks[0])}, "
            f"index-zh.html has {len(blocks[1])}"
        )
        return 1
    if not blocks[0]:
        print("ERROR: no diagram miniatures found in index.html")
        return 1

    failures = 0
    for position, (en, zh) in enumerate(zip(blocks[0], blocks[1]), start=1):
        if _mini_svg_geometry(en) != _mini_svg_geometry(zh):
            print(f"ERROR: miniature {position}: geometry drifted between index.html and index-zh.html")
            failures += 1
            continue
        if _mini_svg_labels(en) != _mini_svg_labels(zh):
            print(f"ERROR: miniature {position}: label count differs between index.html and index-zh.html")
            failures += 1
            continue
        if verbose:
            print(f"OK: miniature {position}: geometry in sync")

    if failures:
        return 1
    print(f"OK: {len(blocks[0])} homepage miniatures in sync across index.html and index-zh.html")
    return 0


# Layout functions that count as "divider" slides (break monotony).
_DIVIDER_FUNCS = {"chapter_slide"}
# Layout functions that count as "density variation" slides.
_DENSITY_VARIATION_FUNCS = {"quote_slide", "metrics_slide"}
# Layout function call pattern in slides.py source.
_SLIDE_CALL = re.compile(r"^\s*(\w+_slide)\s*\(")


def _parse_slide_sequence(src: Path) -> list[str]:
    """Return the ordered list of slide-function names called in main()."""
    text = src.read_text(encoding="utf-8", errors="replace")
    in_main = False
    sequence: list[str] = []
    for line in text.splitlines():
        if re.match(r"^def main\s*\(", line):
            in_main = True
            continue
        if in_main and re.match(r"^def \w", line):
            break
        if in_main:
            m = _SLIDE_CALL.match(line)
            if m:
                sequence.append(m.group(1))
    return sequence


def check_rhythm(targets: list[str]) -> int:
    """Scan slide templates for monotony: too many consecutive content_slides,
    missing dividers, and missing density variation.

    Usage: python3 scripts/build.py --check-rhythm [slides] [slides-en]
    When no targets are given, checks all PPTX_TARGETS.
    """
    names = targets if targets else list(PPTX_TARGETS.keys())
    failures = 0

    for name in names:
        spec = PPTX_TARGETS.get(name)
        if spec is None:
            print(f"ERROR: {name}: not a known slides target")
            failures += 1
            continue
        src = TEMPLATES / spec.source
        if not src.exists():
            print(f"ERROR: {name}: source not found ({src})")
            failures += 1
            continue

        seq = _parse_slide_sequence(src)
        if not seq:
            print(f"WARN: {name}: no slide calls found in main()")
            continue

        issues: list[str] = []

        # Rule 1: no run of more than 5 consecutive content_slides.
        run = 0
        max_run = 0
        for fn in seq:
            if fn == "content_slide":
                run += 1
                max_run = max(max_run, run)
            else:
                run = 0
        if max_run > 5:
            issues.append(f"longest content_slide run is {max_run} (limit 5)")

        # Rule 2: decks >= 12 slides need at least one chapter_slide divider.
        if len(seq) >= 12 and not any(fn in _DIVIDER_FUNCS for fn in seq):
            issues.append(f"{len(seq)} slides with no chapter_slide divider")

        # Rule 3: deck must contain at least one density-variation slide.
        if not any(fn in _DENSITY_VARIATION_FUNCS for fn in seq):
            issues.append("no quote_slide or metrics_slide for density variation")

        if issues:
            for issue in issues:
                print(f"WARN: {name}: {issue}")
            failures += 1
        else:
            print(f"OK: {name}: rhythm ok ({len(seq)} slides, max run {max_run})")

    return 0 if failures == 0 else 1


# ------------------------- entry -------------------------

def main(argv: list[str]) -> int:
    args = argv[1:]
    if not args:
        return build_all()
    if args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if args[0] == "--check":
        verbose = "-v" in args[1:] or "--verbose" in args[1:]
        css_result = check_all(verbose)
        sync_result = sync_check(verbose)
        parity_result = check_index_parity(verbose)
        return max(css_result, sync_result, parity_result)
    if args[0] == "--sync":
        verbose = "-v" in args[1:] or "--verbose" in args[1:]
        return sync_check(verbose)
    if args[0] == "--check-index":
        verbose = "-v" in args[1:] or "--verbose" in args[1:]
        return check_index_parity(verbose)
    if args[0] == "--doctor":
        return run_doctor()
    if args[0] == "--verify":
        target = args[1] if len(args) > 1 and not args[1].startswith("-") else None
        return verify_all(target)
    if args[0] == "--check-orphans":
        return check_orphans(args[1:])
    if args[0] in ("--check-placeholders", "--verify-filled"):
        return check_placeholders(args[1:])
    if args[0] == "--check-rhythm":
        slide_targets = [a for a in args[1:] if not a.startswith("-")]
        return check_rhythm(slide_targets)
    return build_single(args[0])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
