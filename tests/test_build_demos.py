"""The showcase demos are published artifacts, so they pass the gate that judges those.

`build_demos.py` renders into `assets/demos/`, which is tracked. It used to
measure nothing, so a demo could carry text off the page and still be rebuilt
over the one that was there. A demo now passes the geometry gate before it
replaces anything, and `--check` reports a demo that would not.
"""

import contextlib
import io
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_demos  # noqa: E402

NEEDS_POPPLER = skipUnless(shutil.which("pdftotext"), "the geometry gate reads a PDF with Poppler")

CLEAN = "<html><body><p>Three days to half a day.</p></body></html>"
OVERFLOWING = (
    "<html><body><p>Three days.</p>"
    '<div style="position:absolute; left:480pt; top:100pt; white-space:nowrap; font:20pt serif">'
    "OVERFLOWING</div></body></html>"
)


def _pdf(path: Path, body: str) -> Path:
    from weasyprint import HTML

    HTML(string=body).write_pdf(str(path))
    return path


def _png(path: Path) -> Path:
    from PIL import Image

    Image.new("RGB", (1241, 1754), "#F6F0EA").save(path)
    return path


@NEEDS_POPPLER
class GeometryGateTests(TestCase):
    def test_a_clean_pdf_has_no_geometry_issue(self) -> None:
        with TemporaryDirectory() as raw:
            pdf = _pdf(Path(raw) / "demo.pdf", CLEAN)
            self.assertEqual([], build_demos.geometry_issues(pdf))

    def test_a_pdf_with_text_past_the_page_edge_is_reported(self) -> None:
        with TemporaryDirectory() as raw:
            pdf = _pdf(Path(raw) / "demo.pdf", OVERFLOWING)
            issues = build_demos.geometry_issues(pdf)
        self.assertTrue(any("page-overflow" in issue for issue in issues), issues)
        self.assertTrue(any("OVERFLOW" in issue for issue in issues), issues)

    def test_a_missing_pdf_is_reported(self) -> None:
        self.assertEqual(["no PDF"], build_demos.geometry_issues(Path("/nonexistent/demo.pdf")))


@NEEDS_POPPLER
class RebuildTests(TestCase):
    def test_a_clean_demo_is_rebuilt(self) -> None:
        with TemporaryDirectory() as raw:
            demos = Path(raw)
            (demos / "demo-x.html").write_text(CLEAN, encoding="utf-8")
            with mock.patch.object(build_demos, "DEMOS", demos):
                with contextlib.redirect_stdout(io.StringIO()):
                    code = build_demos.main(["--only", "demo-x"])
            self.assertEqual(0, code)
            self.assertTrue((demos / "demo-x.pdf").is_file())
            self.assertTrue((demos / "demo-x.png").is_file())

    def test_a_demo_that_overflows_is_not_published(self) -> None:
        with TemporaryDirectory() as raw:
            demos = Path(raw)
            (demos / "demo-x.html").write_text(OVERFLOWING, encoding="utf-8")
            (demos / "demo-x.pdf").write_bytes(b"previous")
            buffer = io.StringIO()
            with mock.patch.object(build_demos, "DEMOS", demos):
                with contextlib.redirect_stdout(buffer):
                    code = build_demos.main(["--only", "demo-x"])
            self.assertEqual(1, code)
            self.assertEqual(b"previous", (demos / "demo-x.pdf").read_bytes())
            self.assertFalse((demos / "demo-x.png").exists())
            self.assertIn("OVERFLOW", buffer.getvalue())
            self.assertIn("refused by the geometry gate", buffer.getvalue())

    def test_the_check_reports_a_demo_whose_pdf_overflows(self) -> None:
        with TemporaryDirectory() as raw:
            demos = Path(raw)
            (demos / "demo-x.html").write_text(CLEAN, encoding="utf-8")
            _pdf(demos / "demo-x.pdf", OVERFLOWING)
            _png(demos / "demo-x.png")
            buffer = io.StringIO()
            with mock.patch.object(build_demos, "DEMOS", demos):
                with contextlib.redirect_stdout(buffer):
                    code = build_demos.main(["--check"])
            self.assertEqual(1, code)
            self.assertIn("STALE demo-x: p1 page-overflow", buffer.getvalue())


@NEEDS_POPPLER
class GenreBackedTests(TestCase):
    """Six demos have no HTML: they are built from a document fixture."""

    STEM = "demo-qinglan-onepager-zh"

    def test_a_genre_backed_demo_can_be_named_on_its_own(self) -> None:
        with TemporaryDirectory() as raw:
            tmp = Path(raw)
            demos = tmp / "demos"
            demos.mkdir()
            example = _pdf(tmp / "one-pager.pdf", CLEAN)
            with mock.patch.object(build_demos, "DEMOS", demos):
                with mock.patch.object(build_demos, "document_pdf", return_value=example):
                    with mock.patch.object(build_demos, "capture", lambda pdf, png: _png(png)):
                        with contextlib.redirect_stdout(io.StringIO()):
                            code = build_demos.main(["--only", self.STEM])
            self.assertEqual(0, code)
            self.assertEqual(example.read_bytes(), (demos / f"{self.STEM}.pdf").read_bytes())

    def test_a_genre_build_that_was_refused_leaves_the_demo_as_it_was(self) -> None:
        with TemporaryDirectory() as raw:
            demos = Path(raw) / "demos"
            demos.mkdir()
            (demos / f"{self.STEM}.pdf").write_bytes(b"previous")
            buffer = io.StringIO()
            with mock.patch.object(build_demos, "DEMOS", demos):
                with mock.patch.object(build_demos, "document_pdf", return_value=None):
                    with contextlib.redirect_stdout(buffer):
                        code = build_demos.main(["--only", self.STEM])
            self.assertEqual(1, code)
            self.assertEqual(b"previous", (demos / f"{self.STEM}.pdf").read_bytes())
            self.assertIn("did not pass its gates", buffer.getvalue())
