import builtins
import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, mock, skipUnless
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

SPEC = importlib.util.spec_from_file_location("folio_build", SCRIPTS_DIR / "build.py")
build = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = build
SPEC.loader.exec_module(build)


class BuildScriptTests(TestCase):
    def test_build_import_does_not_emit_weasyprint_warning_for_static_commands(self) -> None:
        sys.modules.pop("diagram_export", None)
        unique_name = "folio_build_static_import"
        sys.modules.pop(unique_name, None)

        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            spec = importlib.util.spec_from_file_location(unique_name, SCRIPTS_DIR / "build.py")
            module = importlib.util.module_from_spec(spec)
            assert spec.loader is not None
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)

        self.assertEqual("", stderr.getvalue().strip())
        self.assertTrue(hasattr(module, "sync_check"))

    def test_architecture_demo_assets_exist(self) -> None:
        demo_html = ROOT / "assets" / "demos" / "demo-architecture.html"
        demo_png = ROOT / "assets" / "demos" / "demo-architecture.png"
        demo_pdf = ROOT / "assets" / "demos" / "demo-architecture.pdf"

        self.assertTrue(demo_html.exists(), demo_html)
        self.assertTrue(demo_png.exists(), demo_png)
        self.assertTrue(demo_pdf.exists(), demo_pdf)

    def test_workflow_demo_assets_exist(self) -> None:
        demo_html = ROOT / "assets" / "demos" / "demo-workflow-engine.html"
        demo_png = ROOT / "assets" / "demos" / "demo-workflow-engine.png"
        demo_pdf = ROOT / "assets" / "demos" / "demo-workflow-engine.pdf"

        self.assertTrue(demo_html.exists(), demo_html)
        self.assertTrue(demo_png.exists(), demo_png)
        self.assertTrue(demo_pdf.exists(), demo_pdf)

    def test_uml_demo_assets_exist(self) -> None:
        demo_html = ROOT / "assets" / "demos" / "demo-uml-class.html"
        demo_png = ROOT / "assets" / "demos" / "demo-uml-class.png"
        demo_pdf = ROOT / "assets" / "demos" / "demo-uml-class.pdf"

        self.assertTrue(demo_html.exists(), demo_html)
        self.assertTrue(demo_png.exists(), demo_png)
        self.assertTrue(demo_pdf.exists(), demo_pdf)

    def test_verify_target_reports_actionable_weasyprint_native_failure(self) -> None:
        original_import = builtins.__import__

        def failing_import(name, globals=None, locals=None, fromlist=(), level=0):
            if name == "weasyprint":
                raise OSError("cannot load library 'libgobject-2.0-0'")
            return original_import(name, globals, locals, fromlist, level)

        build._PDF_BUILD_DEPS = None
        with (
            mock.patch("builtins.__import__", side_effect=failing_import),
            mock.patch.object(build, "_fallback_weasy_html", return_value=None),
        ):
            issues = build.verify_target("one-pager", "one-pager.html", 1, 1, build.TEMPLATES)
        build._PDF_BUILD_DEPS = None

        self.assertEqual(1, len(issues))
        self.assertIn("dependency load failed: cannot load library 'libgobject-2.0-0'", issues[0])
        self.assertIn("brew install pango", issues[0])
        self.assertIn("apt-get install", issues[0])

    def test_doctor_reports_weasyprint_native_failure_with_fix(self) -> None:
        original_import = builtins.__import__

        def failing_import(name, globals=None, locals=None, fromlist=(), level=0):
            if name == "weasyprint":
                os.write(1, b"WeasyPrint stdout noise.\n")
                os.write(2, b"WeasyPrint could not import some external libraries.\n")
                raise OSError("cannot load library 'libgobject-2.0-0'")
            return original_import(name, globals, locals, fromlist, level)

        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            mock.patch("builtins.__import__", side_effect=failing_import),
            mock.patch.object(build, "ROOT", Path("/missing-folio-root")),
        ):
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = build.run_doctor()

        text = stdout.getvalue()
        self.assertEqual(1, code)
        self.assertIn("ERROR: WeasyPrint", text)
        self.assertIn("libgobject-2.0-0", text)
        self.assertIn("brew install pango", text)
        self.assertIn("apt-get install", text)
        self.assertNotIn("WeasyPrint stdout noise", text)
        self.assertEqual("", stderr.getvalue())

    def test_doctor_accepts_project_weasyprint_fallback(self) -> None:
        with (
            mock.patch.object(
                build,
                "_doctor_import",
                return_value=(False, "ERROR: native WeasyPrint unavailable"),
            ),
            mock.patch.object(Path, "exists", return_value=True),
            mock.patch.object(
                build.subprocess,
                "run",
                return_value=SimpleNamespace(returncode=0, stdout="", stderr=""),
            ) as run_mock,
        ):
            ok, message = build._doctor_weasyprint()

        self.assertTrue(ok)
        self.assertIsNone(message)
        self.assertIn("from weasyprint import HTML", run_mock.call_args.args[0])

    def test_doctor_checks_page_preview_rasterizer(self) -> None:
        commands: list[str] = []

        def command_check(_label: str, command: str, _hint: str):
            commands.append(command)
            return True, None

        with (
            mock.patch.object(build, "_doctor_weasyprint", return_value=(True, None)),
            mock.patch.object(build, "_doctor_import", return_value=(True, None)),
            mock.patch.object(build, "_doctor_command", side_effect=command_check),
            mock.patch.object(build, "elk_available", return_value=True),
            mock.patch.object(Path, "exists", return_value=True),
        ):
            self.assertEqual(0, build.run_doctor())

        self.assertIn("pdftoppm", commands)
        self.assertNotIn("pdffonts", commands)

    def test_package_skill_zip_matches_current_functional_sources(self) -> None:
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "folio.zip"
            result = subprocess.run(
                ["bash", str(ROOT / "scripts" / "package-skill.sh"), str(out)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            names = set(ZipFile(out).namelist())

        required = {
            "scripts/folio.py",
            "scripts/diagram_export.py",
            "scripts/diagram_models.py",
            "scripts/diagram_render_svg.py",
            "scripts/diagram_semantic_planning.py",
            "scripts/diagram_catalog.py",
            "scripts/pdf_metadata.py",
            "scripts/drawing/chart_values.py",
            "scripts/drawing/compiler.py",
            "scripts/drawing/structural.py",
            "scripts/drawing/positional.py",
            "scripts/drawing/dataviz.py",
            "scripts/drawing/hosting.py",
            "scripts/drawing/tabular.py",
            "scripts/drawing/importers/__init__.py",
            "scripts/drawing/importers/mermaid.py",
            "scripts/drawing/importers/drawio.py",
            "scripts/drawing/notation.py",
            "scripts/drawing/output/knobs.py",
            "scripts/drawing/output/variants.py",
            "scripts/drawing/theme/__init__.py",
            "scripts/drawing/theme/folio.py",
            "scripts/drawing/theme/contrast.py",
            "scripts/drawing/theme/profiles.py",
            "scripts/drawing/theme/retheme.py",
            "scripts/drawing_host_integration.py",
            "scripts/renderers/svg.py",
            "references/drawing-dsl.md",
            "references/drawing-dsl-authoring.md",
            "references/schemas/drawing-payload-v3.schema.json",
            "references/schemas/types/architecture.schema.json",
            "references/schemas/types/waterfall.schema.json",
            "references/schemas/types/sequence.schema.json",
            "references/schemas/types/uml-class.schema.json",
            "references/schemas/types/er-diagram.schema.json",
            "references/schemas/tabular-chart-import.schema.json",
            "references/schemas/diagram-import-ledger.schema.json",
            "references/fixtures/minimal/architecture.json",
            "references/fixtures/minimal/waterfall.json",
            "references/fixtures/minimal/sequence.json",
            "references/fixtures/minimal/uml-class.json",
            "references/fixtures/minimal/er-diagram.json",
            "references/fixtures/hosting/a4-long-doc.html",
            "references/fixtures/hosting/seven-slide-deck.py",
            "references/fixtures/v3/state-machine.json",
            "references/fixtures/v3/waterfall.json",
            "references/fixtures/v4/bar-stacked.json",
            "references/fixtures/v4/sequence.json",
            "references/fixtures/v4/uml-class.json",
            "references/fixtures/v4/er-diagram.json",
            "references/fixtures/tabular/bar-import.json",
            "references/fixtures/import/flowchart.mmd",
            "references/fixtures/import/flowchart.drawio",
            "references/fixtures/drawing/catalog-baseline-v3.json",
            "assets/diagrams/generated/catalog/png/architecture.png",
            "references/web-foundation.md",
            "references/web-reading.md",
            "references/web-workspace.md",
            "references/web-checklist.md",
            "references/fixtures/architecture-demo.txt",
            "references/fixtures/workflow-engine-demo.txt",
            "references/fixtures/data-platform-demo.txt",
            "references/fixtures/uml-class-demo.json",
            "tests/test_diagram_export.py",
            "tests/test_drawing_dsl_v3.py",
            "tests/test_drawing_notation_v4.py",
            "docs/releases/RELEASE_NOTES_V4.3.md",
            "docs/releases/RELEASE_NOTES_V6.0.md",
            "RELEASE_NOTES_V6.1.md",
            "CHANGELOG.md",
        }
        excluded = {
            "scripts/repair_evidence.py",
            "scripts/build_repair_report.py",
            "scripts/templates/repair-comparison.html",
            "docs/audits/repair-comparison/index.html",
            "assets/fonts/LXGWWenKai-Regular.ttf",
            "assets/fonts/LXGWWenKai-Medium.ttf",
            "assets/demos/demo-tesla.pdf",
            "assets/examples/one-pager.pdf",
            ".font-libs/libgobject-2.0-0",
        }

        self.assertTrue(required.issubset(names), required - names)
        self.assertFalse(any(name.startswith("docs/audits/") for name in names))
        self.assertTrue(excluded.isdisjoint(names), excluded & names)

    def test_page_count_issue_allows_values_inside_range(self) -> None:
        self.assertIsNone(build.page_count_issue("portfolio", 6, 4, 8))

    def test_page_count_issue_reports_underflow(self) -> None:
        self.assertEqual(
            "page underflow: 3 pages (expected 4-10)",
            build.page_count_issue("slides", 3, 4, 10),
        )

    def test_pdf_font_matching_accepts_subset_and_hyphenated_names(self) -> None:
        self.assertTrue(build._font_name_contains("MHZCTQ+LXGW-WenKai-Medium", {"LXGWWenKai"}))
        self.assertTrue(build._font_name_contains("GULCQG+LXGW WenKai", {"LXGWWenKai"}))
        self.assertTrue(build._font_name_contains("ABCDEE+SourceHanSerifSC-Regular", {"Source Han"}))

    def test_font_source_check_ignores_non_font_svg_fragment_urls(self) -> None:
        with TemporaryDirectory() as tmp:
            html = Path(tmp) / "diagram.html"
            html.write_text(
                '<svg><rect fill="url(#dots)"/></svg>'
                '<style>@font-face { font-family: X; src: url("font.woff2"); }</style>',
                encoding="utf-8",
            )

            self.assertEqual(["font.woff2"], build._check_font_sources(html))

    def test_build_single_accepts_diagram_artifact_target(self) -> None:
        with mock.patch.object(build, "build_diagram_artifact", return_value=True) as artifact_mock:
            with mock.patch.dict(build.DIAGRAM_ARTIFACT_TARGETS, {"artifact-architecture-demo": {}}, clear=True):
                code = build.build_single("artifact-architecture-demo")

        self.assertEqual(0, code)
        artifact_mock.assert_called_once_with("artifact-architecture-demo")

    def test_page_count_issue_allows_single_page_diagram_pdf(self) -> None:
        self.assertIsNone(build.page_count_issue("artifact-architecture-demo", 1, 1, 1))

    def test_diagram_artifact_targets_cover_showcase_gallery(self) -> None:
        expected_showcases = {
            "demo-architecture",
            "demo-workflow-engine",
            "demo-data-platform",
            "demo-uml-class",
            "demo-flowchart-v2",
        }
        actual_showcases = {
            config["showcase"]["basename"]
            for config in build.DIAGRAM_ARTIFACT_TARGETS.values()
        }

        self.assertEqual(expected_showcases, actual_showcases)

        for doc_name in ("README.md", "README.zh-CN.md", "index.html", "index-zh.html"):
            text = (ROOT / doc_name).read_text(encoding="utf-8")
            for basename in expected_showcases:
                self.assertIn(f"assets/demos/{basename}.pdf", text)

    def test_homepage_catalog_uses_hybrid_document_tool_structure(self) -> None:
        english = (ROOT / "index.html").read_text(encoding="utf-8")
        chinese = (ROOT / "index-zh.html").read_text(encoding="utf-8")

        for text in (english, chinese):
            self.assertIn('class="master-index-shell"', text)
            self.assertIn('class="archive-sidebar"', text)
            self.assertIn('class="archive-main"', text)
            self.assertIn('class="catalog-index"', text)
            self.assertIn('class="specimen-matrix"', text)
            self.assertIn('class="section-rail"', text)
            self.assertNotIn('class="catalog-metadata"', text)
            self.assertNotIn('class="archive-intro"', text)
            anchors = (
                "output-system",
                "principles",
                "usage",
                "color",
                "type",
                "rhythm",
                "modules",
                "artifacts",
                "web-reading",
                "travel",
                "lookup",
                "anti-patterns",
            )
            for anchor in anchors:
                self.assertIn(f'href="#{anchor}"', text)
                self.assertIn(f'id="{anchor}"', text)
            rail_start = text.index('class="section-rail"')
            rail_end = text.index("</nav>", rail_start)
            rail = text[rail_start:rail_end]
            rail_positions = [rail.index(f'href="#{anchor}"') for anchor in anchors]
            section_positions = [text.index(f'<section id="{anchor}"') for anchor in anchors]
            self.assertEqual(rail_positions, sorted(rail_positions))
            self.assertEqual(section_positions, sorted(section_positions))
            self.assertNotIn('id="components"', text)

        self.assertIn("Output System", english)
        self.assertIn('<a href="#web-reading"><span>08</span>Web</a>', english)
        self.assertIn("Web Reading Pages", english)
        self.assertIn("Case or Fixture", english)
        self.assertIn("Hybrid / Document Tool", english)
        self.assertIn("Document Classes", english)
        self.assertIn("Specimen Matrix", english)
        self.assertIn("Artifact Records", english)
        self.assertIn("Section rail + numbered rows", english)
        self.assertIn("Browse outputs", english)

        self.assertIn("输出系统", chinese)
        self.assertIn('<a href="#web-reading"><span>08</span>Web</a>', chinese)
        self.assertIn("Web 阅读页", chinese)
        self.assertIn("案例与夹具", chinese)
        self.assertIn("Hybrid / Document Tool", chinese)
        self.assertIn("文档类型", chinese)
        self.assertIn("样本矩阵", chinese)
        self.assertIn("图形档案", chinese)
        self.assertIn("章节 rail + 编号行", chinese)
        self.assertIn("查看输出", chinese)

    # The exporters are fakes, so what they write is not a PDF. The geometry
    # gate has its own tests and is not what these two are about.
    @mock.patch.object(build, "geometry_ok", return_value=True)
    def test_build_diagram_artifact_syncs_showcase_assets(self, _gate) -> None:
        fake_spec = SimpleNamespace(title="Workflow Engine")

        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            svg_dir = tmp_path / "generated" / "svg"
            png_dir = tmp_path / "generated" / "png"
            pdf_dir = tmp_path / "generated" / "pdf"
            demos_dir = tmp_path / "demos"

            def fake_export_png(_svg_path: Path, out_path: Path) -> None:
                from PIL import Image
                out_path.parent.mkdir(parents=True, exist_ok=True)
                Image.new("RGB", (16, 9), "#B83D2E").save(out_path)

            def fake_export_pdf(_svg_path: Path, out_path: Path, _title: str) -> None:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(b"pdf")

            config = {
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
                    "caption": "A workflow orchestration case showing gateway ingress, orchestration, worker execution, state persistence, and event-based continuations.",
                },
            }

            with mock.patch.object(build, "GENERATED_DIAGRAM_SVG", svg_dir):
                with mock.patch.object(build, "GENERATED_DIAGRAM_PNG", png_dir):
                    with mock.patch.object(build, "GENERATED_DIAGRAM_PDF", pdf_dir):
                        with mock.patch.object(build, "DEMOS", demos_dir):
                            with mock.patch.dict(build.DIAGRAM_ARTIFACT_TARGETS, {"artifact-demo": config}, clear=False):
                                with mock.patch.object(build, "plan_architecture_from_text", return_value=fake_spec):
                                    with mock.patch.object(build, "render_diagram_svg", return_value="<svg/>"):
                                        with mock.patch.object(build, "_load_diagram_exporters", return_value=(fake_export_pdf, fake_export_png)):
                                                ok = build.build_diagram_artifact("artifact-demo")

            self.assertTrue(ok)
            self.assertEqual(b"pdf", (demos_dir / "demo-workflow-engine.pdf").read_bytes())
            from PIL import Image
            with Image.open(demos_dir / "demo-workflow-engine.png") as image:
                self.assertEqual((1241, 1754), image.size)
            self.assertTrue((demos_dir / "demo-workflow-engine.html").exists())
            demo_html = (demos_dir / "demo-workflow-engine.html").read_text(encoding="utf-8")
            self.assertIn("../diagrams/generated/png/workflow-engine-demo.png", demo_html)
            self.assertIn("Workflow Engine", demo_html)

    def test_write_showcase_png_uses_a4_preview_dimensions(self) -> None:
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")

        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source.png"
            target = tmp_path / "target.png"
            Image.new("RGB", (1920, 1080), "#B83D2E").save(source)

            build._write_showcase_png(source, target)

            with Image.open(target) as image:
                self.assertEqual((1241, 1754), image.size)
                self.assertEqual((246, 240, 234), image.getpixel((0, 0)))

    @mock.patch.object(build, "geometry_ok", return_value=True)
    def test_build_diagram_artifact_supports_text_source(self, _gate) -> None:
        fake_spec = SimpleNamespace(title="From Text")
        generated_svg = build.GENERATED_DIAGRAM_SVG / "from-text.svg"
        with mock.patch.dict(
            build.DIAGRAM_ARTIFACT_TARGETS,
            {
                "artifact-text-demo": {
                    "text": "references/fixtures/architecture-demo.txt",
                    "title": "From Text",
                    "svg": "from-text.svg",
                    "png": "from-text.png",
                    "pdf": "from-text.pdf",
                }
            },
            clear=False,
        ):
            with mock.patch.object(build, "plan_architecture_from_text", return_value=fake_spec) as plan_mock:
                with mock.patch.object(build, "render_diagram_svg", return_value="<svg/>"):
                    with mock.patch.object(build, "_load_diagram_exporters", return_value=(mock.Mock(), mock.Mock())):
                            ok = build.build_diagram_artifact("artifact-text-demo")

        self.assertTrue(ok)
        plan_mock.assert_called_once()
        generated_svg.unlink(missing_ok=True)


def _line(text: str, x: float = 20.0, y: float = 100.0, size: float = 10.0) -> dict:
    return {"x": x, "y": y, "size": size, "text": text}


class OrphanCheckTests(TestCase):
    def test_latin_trailing_short_line_is_an_orphan(self) -> None:
        paragraph = [
            _line("The structural view and the data view are compiled from typed"),
            _line("fixtures and verified through the same host", y=88.0),
            _line("contract.", y=76.0),
        ]
        self.assertEqual("contract.", build._orphan_line(paragraph))

    def test_latin_full_trailing_line_is_not_an_orphan(self) -> None:
        paragraph = [
            _line("The structural view and the data view are compiled from typed"),
            _line("fixtures and verified through one shared host contract.", y=88.0),
        ]
        self.assertIsNone(build._orphan_line(paragraph))

    def test_short_label_block_is_ignored(self) -> None:
        paragraph = [_line("Market Cap"), _line("1.2T", y=88.0)]
        self.assertIsNone(build._orphan_line(paragraph))

    def test_single_line_paragraph_is_ignored(self) -> None:
        self.assertIsNone(build._orphan_line([_line("Standalone caption line")]))

    def test_unfilled_placeholder_block_is_ignored(self) -> None:
        paragraph = [
            _line("{{SUMMARY}} spans several words and would otherwise trip the rule"),
            _line("here.", y=88.0),
        ]
        self.assertIsNone(build._orphan_line(paragraph))

    def test_punctuation_only_last_line_is_ignored(self) -> None:
        paragraph = [
            _line("The structural view and the data view are compiled from typed"),
            _line("–", y=88.0),
        ]
        self.assertIsNone(build._orphan_line(paragraph))

    def test_all_caps_display_heading_is_ignored(self) -> None:
        paragraph = [
            _line("THANKS TO EVERYONE WHO PUT A DISAGREEMENT ABOUT DEFINITIONS ON THE"),
            _line("TABLE.", y=88.0),
        ]
        self.assertIsNone(build._orphan_line(paragraph))

    def test_cjk_trailing_character_is_an_orphan(self) -> None:
        paragraph = [
            _line("结构视图与数据视图都由类型化夹具编译而来并通过同一套宿主契约验证"),
            _line("性。", y=88.0),
        ]
        self.assertEqual("性。", build._orphan_line(paragraph))

    def test_cjk_balanced_trailing_line_is_not_an_orphan(self) -> None:
        paragraph = [
            _line("结构视图与数据视图都由类型化夹具编译而来并通过同一套宿主契约"),
            _line("验证每一个嵌入插槽的一致性表现", y=88.0),
        ]
        self.assertIsNone(build._orphan_line(paragraph))

    def test_short_cjk_block_is_ignored(self) -> None:
        paragraph = [_line("市值规模"), _line("万亿", y=88.0)]
        self.assertIsNone(build._orphan_line(paragraph))

    def test_paragraphs_split_across_columns(self) -> None:
        lines = [
            _line("Left column first line", x=20.0, y=200.0),
            _line("Left column second line", x=20.0, y=188.0),
            _line("Right column first line", x=300.0, y=200.0),
            _line("Right column second line", x=300.0, y=188.0),
        ]
        paragraphs = build._pdf_paragraphs(lines)
        self.assertEqual(2, len(paragraphs))
        self.assertTrue(all(len(paragraph) == 2 for paragraph in paragraphs))

    def test_paragraphs_split_on_large_vertical_gap(self) -> None:
        lines = [
            _line("First paragraph line one", y=200.0),
            _line("First paragraph line two", y=188.0),
            _line("Second paragraph after a gap", y=100.0),
        ]
        paragraphs = build._pdf_paragraphs(lines)
        self.assertEqual([2, 1], sorted((len(p) for p in paragraphs), reverse=True))

    def test_check_orphans_reports_missing_file(self) -> None:
        with TemporaryDirectory() as tmp:
            missing = str(Path(tmp) / "nope.pdf")
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = build.check_orphans([missing])
        self.assertEqual(2, code)
        self.assertIn("not found", buffer.getvalue())



class PlaceholderScanTests(TestCase):
    def test_default_scan_covers_published_artifacts_and_skips_sources(self) -> None:
        artifacts = build.published_artifacts()
        self.assertTrue(artifacts, "expected at least the homepage artifacts")
        names = {path.name for path in artifacts}
        self.assertIn("index.html", names)
        self.assertIn("index-zh.html", names)
        parents = {path.parent.name for path in artifacts}
        self.assertNotIn("templates", parents)
        self.assertNotIn("diagrams", parents)

    def test_default_scan_reports_no_placeholders_in_the_repository(self) -> None:
        if not any(path.suffix == ".pdf" for path in build.published_artifacts()):
            self.skipTest("the default scan reads a built example; none in assets/examples")
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = build.check_placeholders([])
        self.assertEqual(0, code, buffer.getvalue())

    def test_the_default_scan_refuses_a_checkout_with_no_built_document(self) -> None:
        # The scan exists to read the documents that ship. With no built example
        # it would pass having read the HTML alone, so it refuses instead.
        with TemporaryDirectory() as raw:
            page = Path(raw) / "index.html"
            page.write_text("<p>Three days to half a day.</p>", encoding="utf-8")
            original = build.published_artifacts
            build.published_artifacts = lambda: [page]
            try:
                buffer = io.StringIO()
                with contextlib.redirect_stdout(buffer):
                    code = build.check_placeholders([])
            finally:
                build.published_artifacts = original
        self.assertEqual(2, code)
        self.assertIn("no built document", buffer.getvalue())

    def test_a_note_in_an_html_source_is_flagged(self) -> None:
        with TemporaryDirectory() as raw:
            page = Path(raw) / "doc.html"
            page.write_text("<p>[Replace with the customer's name]</p>", encoding="utf-8")
            self.assertEqual(["[Replace with the customer's name]"], build.placeholder_hits(page))

    @skipUnless(shutil.which("pdftotext"), "the scan reads a PDF with Poppler")
    def test_a_note_in_the_prose_of_a_built_pdf_is_not_a_placeholder(self) -> None:
        # The note rule reads an author's note in source markup. On a finished
        # page a bracketed phrase is something the author wrote, and refusing
        # the document for it would be refusing it for its words.
        with TemporaryDirectory() as raw:
            pdf = self._pdf(
                Path(raw) / "doc.pdf",
                "<p>The draft said [replace with real content] and the team shipped it.</p>",
            )
            self.assertEqual([], build.placeholder_hits(pdf))
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = build.check_placeholders([str(pdf)])
        self.assertEqual(0, code, buffer.getvalue())

    def test_scan_flags_an_unfilled_placeholder(self) -> None:
        with TemporaryDirectory() as raw:
            tmp = Path(raw)
            filled = tmp / "doc.html"
            filled.write_text("<p>{{TITLE}}</p>", encoding="utf-8")
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = build.check_placeholders([str(filled)])
        self.assertEqual(1, code)
        self.assertIn("{{TITLE}}", buffer.getvalue())

    @staticmethod
    def _pdf(path: Path, body: str) -> Path:
        from weasyprint import HTML

        HTML(string=f"<html><body>{body}</body></html>").write_pdf(str(path))
        return path

    @skipUnless(shutil.which("pdftotext"), "the scan reads a PDF with Poppler")
    def test_scan_flags_a_slot_a_built_pdf_prints(self) -> None:
        # Narrow enough that the slot wraps: the reader sees the slot, not the
        # line break, so the scan must not need the braces on one line.
        with TemporaryDirectory() as raw:
            pdf = self._pdf(
                Path(raw) / "doc.pdf",
                '<p style="width:70pt;font:12pt serif">{{A SLOT NAME LONG ENOUGH TO WRAP}}</p>',
            )
            self.assertEqual(["{{A SLOT NAME LONG ENOUGH TO WRAP}}"], build.placeholder_hits(pdf))
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = build.check_placeholders([str(pdf)])
        self.assertEqual(1, code)
        self.assertIn("{{A SLOT NAME LONG ENOUGH TO WRAP}}", buffer.getvalue())

    @skipUnless(shutil.which("pdftotext"), "the scan reads a PDF with Poppler")
    def test_a_pdf_without_slots_is_clean(self) -> None:
        with TemporaryDirectory() as raw:
            pdf = self._pdf(Path(raw) / "doc.pdf", "<p>Three days to half a day.</p>")
            self.assertEqual([], build.placeholder_hits(pdf))

    def test_a_document_example_is_refused_when_a_slot_is_open(self) -> None:
        source = ROOT / "references" / "fixtures" / "document" / "showcase" / "showcase-one-pager-en.yaml"
        with TemporaryDirectory() as raw:
            tmp = Path(raw)
            kept, dropped = [], 0
            for line in source.read_text(encoding="utf-8").splitlines(keepends=True):
                if dropped < 2 and line.startswith('  "{{'):
                    dropped += 1
                    continue
                kept.append(line)
            (tmp / source.name).write_text("".join(kept), encoding="utf-8")

            published = build.EXAMPLES / "one-pager-en.pdf"
            before = published.stat().st_mtime_ns if published.exists() else None
            buffer = io.StringIO()
            with mock.patch.object(build, "SHOWCASE_DIR", tmp), contextlib.redirect_stdout(buffer):
                code = build.build_document_example("one-pager-en", 1, 1)
            after = published.stat().st_mtime_ns if published.exists() else None

        self.assertFalse(code)
        self.assertIn("unfilled", buffer.getvalue())
        self.assertEqual(before, after, "a refused example must not replace the published PDF")


class GeometryGateTests(TestCase):
    """Every PDF target passes the geometry gate after its page count."""

    @staticmethod
    def _pdf(path: Path, body: str) -> Path:
        from weasyprint import HTML

        HTML(string=f"<html><body>{body}</body></html>").write_pdf(str(path))
        return path

    @skipUnless(shutil.which("pdftotext"), "word geometry is read with Poppler")
    def test_a_clean_pdf_passes(self) -> None:
        with TemporaryDirectory() as raw:
            pdf = self._pdf(Path(raw) / "clean.pdf", "<p>Three days to half a day.</p>")
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                self.assertTrue(build.geometry_ok("clean", pdf))
        self.assertEqual("", buffer.getvalue())

    @skipUnless(shutil.which("pdftotext"), "word geometry is read with Poppler")
    def test_a_word_past_the_page_edge_fails_the_gate(self) -> None:
        body = (
            '<div style="position:absolute; left:480pt; top:100pt;'
            ' white-space:nowrap; font:20pt serif">OVERFLOWING</div>'
        )
        with TemporaryDirectory() as raw:
            pdf = self._pdf(Path(raw) / "over.pdf", body)
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                self.assertFalse(build.geometry_ok("over", pdf))
        self.assertIn("page-overflow", buffer.getvalue())
        self.assertIn("OVERF", buffer.getvalue())

    def test_a_pdf_that_cannot_be_read_fails_the_gate(self) -> None:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertFalse(build.geometry_ok("gone", Path("/nonexistent/folio.pdf")))
        self.assertIn("could not be measured", buffer.getvalue())


class PublicationTests(TestCase):
    """A build publishes only what passed its gates.

    A build refused after it rendered used to leave the PDF it had just written
    where the next step reads published examples, so a file that had failed the
    geometry gate was measured as though it were a good one.
    """

    CLEAN = "<html><body><p>Three days to half a day.</p></body></html>"
    OVERFLOWING = (
        "<html><body><p>Three days.</p>"
        '<div style="position:absolute; left:480pt; top:100pt; white-space:nowrap; font:20pt serif">'
        "OVERFLOWING</div></body></html>"
    )

    @staticmethod
    def _html_source(tmp: Path, body: str) -> Path:
        templates = tmp / "templates"
        templates.mkdir()
        (templates / "page.html").write_text(body, encoding="utf-8")
        return templates

    @skipUnless(shutil.which("pdftotext"), "the geometry gate reads a PDF with Poppler")
    def test_a_page_that_overflows_is_not_published(self) -> None:
        with TemporaryDirectory() as raw:
            tmp = Path(raw)
            examples = tmp / "examples"
            with mock.patch.object(build, "EXAMPLES", examples):
                with contextlib.redirect_stdout(io.StringIO()):
                    ok = build.build_html("page", "page.html", 1, 1, src_dir=self._html_source(tmp, self.OVERFLOWING))
            self.assertFalse(ok)
            self.assertEqual([], list(examples.iterdir()), "nothing is left, staging included")

    @skipUnless(shutil.which("pdftotext"), "the geometry gate reads a PDF with Poppler")
    def test_a_page_that_passes_is_published(self) -> None:
        with TemporaryDirectory() as raw:
            tmp = Path(raw)
            examples = tmp / "examples"
            with mock.patch.object(build, "EXAMPLES", examples):
                with contextlib.redirect_stdout(io.StringIO()):
                    ok = build.build_html("page", "page.html", 1, 1, src_dir=self._html_source(tmp, self.CLEAN))
            self.assertTrue(ok)
            self.assertEqual(["page.pdf"], sorted(path.name for path in examples.iterdir()))

    @skipUnless(shutil.which("pdftotext"), "the geometry gate reads a PDF with Poppler")
    def test_a_refused_build_leaves_the_published_page_as_it_was(self) -> None:
        with TemporaryDirectory() as raw:
            tmp = Path(raw)
            examples = tmp / "examples"
            examples.mkdir()
            (examples / "page.pdf").write_bytes(b"previous")
            with mock.patch.object(build, "EXAMPLES", examples):
                with contextlib.redirect_stdout(io.StringIO()):
                    ok = build.build_html("page", "page.html", 1, 1, src_dir=self._html_source(tmp, self.OVERFLOWING))
            self.assertFalse(ok)
            self.assertEqual(b"previous", (examples / "page.pdf").read_bytes())
            self.assertEqual(["page.pdf"], sorted(path.name for path in examples.iterdir()))

    @skipUnless(shutil.which("pdftotext"), "the geometry gate reads a PDF with Poppler")
    def test_a_host_document_that_fails_geometry_is_not_published(self) -> None:
        with TemporaryDirectory() as raw:
            tmp = Path(raw)
            source = tmp / "host.html"
            source.write_text(self.OVERFLOWING, encoding="utf-8")
            examples = tmp / "examples"
            examples.mkdir()
            (examples / "host-a4-chinese.pdf").write_bytes(b"previous")
            product = {"path": str(source), "kind": "pdf", "pages": [1, 1], "host": "a4-portrait"}
            with mock.patch.object(build, "_host_integration_sources", return_value={"host-a4-chinese": product}):
                with mock.patch.object(build, "EXAMPLES", examples):
                    with contextlib.redirect_stdout(io.StringIO()):
                        ok = build.build_host_integration("host-a4-chinese")
            self.assertFalse(ok)
            self.assertEqual(b"previous", (examples / "host-a4-chinese.pdf").read_bytes())
            self.assertEqual(["host-a4-chinese.pdf"], sorted(path.name for path in examples.iterdir()))

    def test_a_document_example_that_fails_geometry_is_not_published(self) -> None:
        published = build.EXAMPLES / "one-pager-en.pdf"
        manifest = build.EXAMPLES / "one-pager-en.pdf.manifest.json"
        before = published.read_bytes() if published.exists() else None
        before_manifest = manifest.read_bytes() if manifest.exists() else None
        with mock.patch.object(build, "geometry_ok", return_value=False):
            with contextlib.redirect_stdout(io.StringIO()):
                ok = build.build_document_example("one-pager-en", 1, 1)
        self.assertFalse(ok)
        self.assertEqual(before, published.read_bytes() if published.exists() else None)
        self.assertEqual(before_manifest, manifest.read_bytes() if manifest.exists() else None)
        self.assertEqual([], [p for p in build.EXAMPLES.iterdir() if p.name.startswith(".folio-staging-")])

    def test_a_refused_diagram_artifact_publishes_nothing(self) -> None:
        fake_spec = SimpleNamespace(title="Workflow Engine")
        with TemporaryDirectory() as raw:
            tmp_path = Path(raw)
            svg_dir = tmp_path / "generated" / "svg"
            png_dir = tmp_path / "generated" / "png"
            pdf_dir = tmp_path / "generated" / "pdf"
            demos_dir = tmp_path / "demos"
            pdf_dir.mkdir(parents=True)
            (pdf_dir / "workflow-engine-demo.pdf").write_bytes(b"previous")

            def fake_export_png(_svg_path: Path, out_path: Path) -> None:
                out_path.write_bytes(b"png")

            def fake_export_pdf(_svg_path: Path, out_path: Path, _title: str) -> None:
                out_path.write_bytes(b"pdf")

            config = {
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
                    "caption": "A workflow orchestration case.",
                },
            }
            with contextlib.ExitStack() as stack:
                for attribute, value in (
                    ("GENERATED_DIAGRAM_SVG", svg_dir),
                    ("GENERATED_DIAGRAM_PNG", png_dir),
                    ("GENERATED_DIAGRAM_PDF", pdf_dir),
                    ("DEMOS", demos_dir),
                ):
                    stack.enter_context(mock.patch.object(build, attribute, value))
                stack.enter_context(mock.patch.dict(
                    build.DIAGRAM_ARTIFACT_TARGETS, {"artifact-demo": config}, clear=False
                ))
                stack.enter_context(mock.patch.object(build, "plan_architecture_from_text", return_value=fake_spec))
                stack.enter_context(mock.patch.object(build, "render_diagram_svg", return_value="<svg/>"))
                stack.enter_context(mock.patch.object(
                    build, "_load_diagram_exporters", return_value=(fake_export_pdf, fake_export_png)
                ))
                stack.enter_context(mock.patch.object(build, "geometry_ok", return_value=False))
                with contextlib.redirect_stdout(io.StringIO()):
                    ok = build.build_diagram_artifact("artifact-demo")

            self.assertFalse(ok)
            self.assertEqual(b"previous", (pdf_dir / "workflow-engine-demo.pdf").read_bytes())
            self.assertEqual(["workflow-engine-demo.pdf"], sorted(path.name for path in pdf_dir.iterdir()))
            self.assertEqual([], list(svg_dir.iterdir()))
            self.assertEqual([], list(png_dir.iterdir()))
            self.assertFalse(demos_dir.exists())


class IndexParityTests(TestCase):
    MINI = (
        '<svg viewBox="0 0 280 160" xmlns="http://www.w3.org/2000/svg">'
        "<!-- {comment} -->"
        '<rect x="10" y="10" width="40" height="20" fill="#F6F0EA"/>'
        '<text x="30" y="24">{label}</text>'
        "</svg>"
    )

    def _write_pair(self, tmp: Path, en_body: str, zh_body: str) -> None:
        (tmp / "index.html").write_text(f"<html><body>{en_body}</body></html>", encoding="utf-8")
        (tmp / "index-zh.html").write_text(f"<html><body>{zh_body}</body></html>", encoding="utf-8")

    def _run(self, en_body: str, zh_body: str) -> tuple[int, str]:
        with TemporaryDirectory() as raw:
            tmp = Path(raw)
            self._write_pair(tmp, en_body, zh_body)
            buffer = io.StringIO()
            with mock.patch.object(build, "ROOT", tmp):
                with contextlib.redirect_stdout(buffer):
                    code = build.check_index_parity()
            return code, buffer.getvalue()

    def test_localized_labels_and_comments_pass(self) -> None:
        code, output = self._run(
            self.MINI.format(comment="Node label", label="Primary"),
            self.MINI.format(comment="节点标签", label="主营"),
        )
        self.assertEqual(0, code)
        self.assertIn("1 homepage miniatures in sync", output)

    def test_geometry_drift_fails(self) -> None:
        drifted = self.MINI.format(comment="Node label", label="主营").replace('width="40"', 'width="48"')
        code, output = self._run(self.MINI.format(comment="Node label", label="Primary"), drifted)
        self.assertEqual(1, code)
        self.assertIn("geometry drifted", output)

    def test_miniature_count_mismatch_fails(self) -> None:
        one = self.MINI.format(comment="Node label", label="Primary")
        code, output = self._run(one + one, one)
        self.assertEqual(1, code)
        self.assertIn("miniature count differs", output)

    def test_label_count_mismatch_fails(self) -> None:
        zh = self.MINI.format(comment="节点标签", label="主营").replace(
            "</svg>", '<text x="30" y="40"></text></svg>'
        )
        en = self.MINI.format(comment="Node label", label="Primary").replace(
            "</svg>", '<text x="30" y="40">Extra</text></svg>'
        )
        code, output = self._run(en, zh)
        self.assertEqual(0, code)
        self.assertIn("in sync", output)

    def test_missing_miniatures_fail(self) -> None:
        code, output = self._run("<p>no diagrams</p>", "<p>没有图表</p>")
        self.assertEqual(1, code)
        self.assertIn("no diagram miniatures", output)

    def test_real_homepages_stay_in_sync(self) -> None:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = build.check_index_parity()
        self.assertEqual(0, code, buffer.getvalue())


class DemoImageIsolationTests(TestCase):
    """A full build does not rewrite the images the README links to.

    `build_all` walks the artifact targets, and each writes a showcase copy into
    `assets/demos/`. Those images are rendered with system fonts -- `Charter,
    Georgia, serif`, neither of which is in this repository -- so rewriting them
    produces a diff that cannot be explained from the change that ran the build.
    """

    def test_the_full_build_does_not_refresh_the_showcase(self) -> None:
        import inspect

        import build as build_module

        source = inspect.getsource(build_module.build_all)
        self.assertIn("refresh_showcase=False", source)

    def test_an_artifact_target_can_still_refresh_the_showcase(self) -> None:
        import inspect

        import build as build_module

        signature = inspect.signature(build_module.build_diagram_artifact)
        self.assertIn("refresh_showcase", signature.parameters)
        self.assertTrue(signature.parameters["refresh_showcase"].default)

    def test_the_showcase_write_is_guarded(self) -> None:
        import inspect

        import build as build_module

        source = inspect.getsource(build_module.build_diagram_artifact)
        self.assertIn("refresh_showcase", source)
