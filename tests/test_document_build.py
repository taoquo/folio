"""Building a document is not the same as rendering a template.

`build.py` renders a template that still contains its fields, so the result is a
structural example. `document_build.py` renders finished content. The pipeline
variable selects how the second is produced, and these tests hold that choice to
being real: each mode runs, the fallback keeps working, and the two paths agree
on what they produce.
"""

import sys
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import document_build  # noqa: E402
import pipeline  # noqa: E402

FIXTURES = ROOT / "references" / "fixtures" / "document"


def _fixture(stem: str = "canonical-zh-one-pager") -> dict:
    import corpus

    path = FIXTURES / "canonical" / f"{stem}.yaml"
    if not path.is_file():
        raise AssertionError(f"fixture missing: {path}")
    return corpus.load_fixture(path)


class PipelineSelectionTests(TestCase):
    def test_every_mode_runs_a_build(self) -> None:
        import tempfile

        data = _fixture()
        for mode in pipeline.MODES:
            with self.subTest(mode=mode):
                with tempfile.TemporaryDirectory() as tmp:
                    outcome = document_build.build(
                        data, Path(tmp) / "out.pdf", pipeline=mode
                    )
                    self.assertIsNone(outcome.error, outcome.error)
                    self.assertEqual(mode, outcome.pipeline)
                    self.assertTrue(Path(outcome.path).is_file())

    def test_the_legacy_path_does_not_need_the_ir(self) -> None:
        # The fallback has to work when the IR is the thing that is broken.
        import tempfile

        data = _fixture()
        with tempfile.TemporaryDirectory() as tmp:
            outcome = document_build.build(data, Path(tmp) / "legacy.pdf", pipeline="legacy")
            self.assertEqual("template", outcome.primary)
            self.assertIsNone(outcome.error)

    def test_the_ir_path_reports_what_it_filled(self) -> None:
        import tempfile

        data = _fixture()
        with tempfile.TemporaryDirectory() as tmp:
            outcome = document_build.build(data, Path(tmp) / "ir.pdf", pipeline="ir")
            self.assertEqual("ir", outcome.primary)
            self.assertGreater(outcome.filled, 0)

    def test_shadow_delivers_the_template_and_also_builds_the_ir(self) -> None:
        import tempfile

        data = _fixture()
        with tempfile.TemporaryDirectory() as tmp:
            outcome = document_build.build(
                data, Path(tmp) / "out.pdf", pipeline="ir-shadow", keep=Path(tmp)
            )
            self.assertEqual("template", outcome.primary)
            self.assertIsNotNone(outcome.shadow_path)
            self.assertTrue(Path(outcome.shadow_path).is_file())

    def test_an_unknown_mode_is_refused(self) -> None:
        with self.assertRaises(pipeline.PipelineError):
            pipeline.resolve("not-a-mode")


class BuildEquivalenceTests(TestCase):
    """Both paths must produce a document of the same length."""

    def test_the_two_paths_agree_on_page_count(self) -> None:
        import tempfile

        for stem in ("canonical-zh-one-pager", "canonical-en-one-pager"):
            with self.subTest(fixture=stem):
                data = _fixture(stem)
                with tempfile.TemporaryDirectory() as tmp:
                    work = Path(tmp)
                    legacy = document_build.build_legacy(data, work / "legacy.pdf")
                    ir = document_build.build_ir(data, work / "ir.pdf")
                    self.assertIsNone(ir.error, ir.error)
                    self.assertEqual(legacy.pages, ir.pages)

    def test_an_invalid_document_is_refused_rather_than_rendered(self) -> None:
        # An empty string is not a value. The validator has no rule about it, so
        # the writer is the one that reports the slot as open and the build is
        # the one that refuses. What must not happen is a page that prints the
        # slot's instructions, or a traceback with no context.
        import tempfile

        data = _fixture()
        broken = dict(data)
        broken["content"] = dict(data.get("content") or {})
        broken["content"]["{{文档主标题（serif，2 行内，动词+名词结构最好）}}"] = ""

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.pdf"
            outcome = document_build.build_ir(broken, out)
            self.assertFalse(out.exists())
        self.assertIn("unfilled", outcome.error or "")
        self.assertEqual(1, len(outcome.missing))


class UnfilledSlotTests(TestCase):
    """A document that would print `{{...}}` is refused, whichever path builds it.

    The engine fills the template's slots; a slot nothing can fill is a gap in
    the content, not a rendering detail. Both paths stop before the renderer,
    because a PDF whose page count, fonts and metadata are all correct is still
    the wrong document when a reader sees the instructions.
    """

    OPEN = (
        "EYEBROW - e.g. Proposal / Report / Exec Summary",
        "Document headline - verb-led, fits in two lines, bookish.",
    )

    def _without_open_slots(self) -> dict:
        data = _fixture("canonical-en-one-pager")
        broken = dict(data)
        content = dict(data.get("content") or {})
        for name in self.OPEN:
            del content[f"{{{{{name}}}}}"]
        broken["content"] = content
        return broken

    def _assert_refused(self, outcome, out: Path) -> None:
        self.assertFalse(out.exists(), "a refused build must not leave a PDF behind")
        self.assertIsNone(outcome.pages)
        self.assertEqual(sorted(self.OPEN), sorted(outcome.missing))
        self.assertIn("2 unfilled placeholder(s)", outcome.error or "")
        for name in self.OPEN:
            self.assertIn(f"{{{{{name}}}}}", outcome.error or "")

    def test_the_ir_path_refuses_and_names_the_open_slots(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.pdf"
            outcome = document_build.build_ir(self._without_open_slots(), out)
            self._assert_refused(outcome, out)
        self.assertEqual("ir", outcome.pipeline)

    def test_the_legacy_path_refuses_and_names_the_open_slots(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.pdf"
            outcome = document_build.build_legacy(self._without_open_slots(), out)
            self._assert_refused(outcome, out)
        self.assertEqual("legacy", outcome.pipeline)

    def test_every_mode_refuses(self) -> None:
        import tempfile

        for mode in pipeline.MODES:
            with self.subTest(mode=mode):
                with tempfile.TemporaryDirectory() as tmp:
                    out = Path(tmp) / "out.pdf"
                    outcome = document_build.build(
                        self._without_open_slots(), out, pipeline=mode
                    )
                    self._assert_refused(outcome, out)

    def test_the_report_lists_every_open_slot(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            outcome = document_build.build_ir(self._without_open_slots(), Path(tmp) / "out.pdf")
        text = document_build.render_text(outcome)
        for name in self.OPEN:
            self.assertIn(f"    unfilled  {{{{{name}}}}}", text)
        self.assertNotIn("not a defect", text)
        payload = outcome.to_json()
        self.assertEqual(sorted(self.OPEN), sorted(payload["missing"]))
        self.assertEqual(2, payload["missing_count"])

    def test_a_complete_document_reports_no_open_slot(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            outcome = document_build.build_ir(_fixture("canonical-en-one-pager"), Path(tmp) / "out.pdf")
        self.assertIsNone(outcome.error)
        self.assertEqual([], outcome.missing)
        self.assertNotIn("missing", outcome.to_json())


class PipelineAgreementTests(TestCase):
    """The pipeline variable chooses how a document is built, not whether it is refused.

    The two paths used to decide for themselves what an open slot is, so a
    document one path refused was delivered by the other. The rule is one rule
    now, and every mode is held to it.
    """

    SUBTITLE = "One-line subtitle or the single sharpest claim."

    def _with_subtitle(self, value: str) -> dict:
        data = _fixture("canonical-en-one-pager")
        broken = dict(data)
        broken["content"] = dict(data.get("content") or {})
        key = next(name for name in broken["content"] if self.SUBTITLE in name)
        broken["content"][key] = value
        return broken

    def _assert_every_mode_refuses(self, fixture: dict, missing: list[str]) -> None:
        import tempfile

        for mode in pipeline.MODES:
            with self.subTest(mode=mode):
                with tempfile.TemporaryDirectory() as tmp:
                    out = Path(tmp) / "out.pdf"
                    outcome = document_build.build(fixture, out, pipeline=mode)
                    self.assertFalse(out.exists(), "a refused build must not leave a PDF behind")
                self.assertEqual(missing, outcome.missing)
                self.assertIn(f"{len(missing)} unfilled placeholder(s)", outcome.error or "")

    def test_a_value_that_looks_like_a_slot_is_refused_by_every_mode(self) -> None:
        # The value is printed as written, so the reader would see a slot.
        self._assert_every_mode_refuses(
            self._with_subtitle("An executive summary on {{SUBTITLE_SLOT}} and quality"),
            ["SUBTITLE_SLOT"],
        )

    def test_an_empty_value_is_refused_by_every_mode(self) -> None:
        # An empty string is not a value: the slot is open whichever path fills.
        self._assert_every_mode_refuses(self._with_subtitle(""), [self.SUBTITLE])

    def test_a_slot_written_only_in_a_comment_does_not_refuse_a_document(self) -> None:
        # The resume template documents {{VAR}} in a comment. A resume that says
        # nothing about it is complete, and both paths build it.
        import tempfile

        data = _fixture("canonical-en-resume")
        content = dict(data.get("content") or {})
        self.assertIn("{{VAR}}", content)
        del content["{{VAR}}"]
        without = dict(data)
        without["content"] = content

        for mode in pipeline.MODES:
            with self.subTest(mode=mode):
                with tempfile.TemporaryDirectory() as tmp:
                    out = Path(tmp) / "out.pdf"
                    outcome = document_build.build(without, out, pipeline=mode)
                    self.assertIsNone(outcome.error, outcome.error)
                    self.assertEqual([], outcome.missing)
                    self.assertTrue(out.is_file())


class IrBuildTests(TestCase):
    """A document that already exists as IR is rendered, or refused in a sentence."""

    IR = ROOT / "references" / "fixtures" / "document" / "ir" / "ir-figure.json"

    def test_an_ir_without_a_genre_is_refused_with_the_argument_that_is_missing(self) -> None:
        # An IR file carries no genre, so the caller names the template. The
        # lookup used to raise, and the terminal got a traceback.
        import tempfile

        self.assertTrue(self.IR.is_file())
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.pdf"
            outcome = document_build.build_from_ir(self.IR, out)
            self.assertFalse(out.exists())
        self.assertIn("--genre", outcome.error or "")
        self.assertEqual([], outcome.missing)

    def test_the_command_line_reports_the_same_thing_without_a_traceback(self) -> None:
        import contextlib
        import io
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                code = document_build.main(["build", "--ir", str(self.IR), "--out", tmp])
        self.assertEqual(1, code)
        self.assertIn("--genre", printed.getvalue())
        self.assertNotIn("Traceback", printed.getvalue())

    def test_a_genre_with_no_template_is_refused_by_name(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            outcome = document_build.build_from_ir(self.IR, Path(tmp) / "out.pdf", genre="not-a-genre")
        self.assertIn("not-a-genre", outcome.error or "")


class ProjectionIntegrationTests(TestCase):
    """The projection reaches the page, and the switch turns it off.

    Modelled on the measurements that justified the default: a document built
    with the projection on must have the same page count as one built with it
    off, because the values projected are the ones the template already uses.
    """

    def _build(self, tmp: Path, name: str, env: dict[str, str]):
        import json
        import os
        import subprocess

        environ = dict(os.environ)
        environ.update(env)
        out = tmp / name
        result = subprocess.run(
            [sys.executable, "scripts/document_build.py", "build",
             "--genre", "one-pager", "--lang", "zh",
             "--out", str(out), "--format", "json"],
            cwd=ROOT, capture_output=True, text=True, env=environ,
        )
        self.assertEqual(0, result.returncode, result.stderr[-400:])
        return json.loads(result.stdout)

    def test_the_projection_is_on_by_default(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            payload = self._build(Path(tmp), "on", {})
        self.assertGreater(payload.get("projected_values", 0), 0)

    def test_the_switch_turns_it_off(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            payload = self._build(Path(tmp), "off", {"FOLIO_STYLE_PROJECTION": "off"})
        self.assertEqual(0, payload.get("projected_values", 0))

    def test_the_page_count_is_the_same_either_way(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            on = self._build(Path(tmp), "on", {})
            off = self._build(Path(tmp), "off", {"FOLIO_STYLE_PROJECTION": "off"})
        self.assertEqual(off["pages"], on["pages"])

    def test_a_manifest_is_written_beside_the_artifact(self) -> None:
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            payload = self._build(Path(tmp), "on", {})
            manifest = Path(payload["manifest_path"])
            self.assertTrue(manifest.is_file())
            data = json.loads(manifest.read_text())
        for key in ("folio_commit", "renderer", "font_manifest_hash", "build_options"):
            with self.subTest(key=key):
                self.assertIn(key, data)

    def test_the_manifest_records_which_template_and_document(self) -> None:
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            payload = self._build(Path(tmp), "on", {})
            data = json.loads(Path(payload["manifest_path"]).read_text())
        self.assertEqual("one-pager.html", data["build_options"]["template"])
        self.assertIn("document_id", data["build_options"])

    def test_the_layout_policy_is_a_separate_switch(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            # Policy on, style projection off: the policy layer still applies.
            payload = self._build(
                Path(tmp), "policy",
                {"FOLIO_STYLE_PROJECTION": "on", "FOLIO_LAYOUT_POLICY": "on"},
            )
        self.assertGreater(payload.get("projected_values", 0), 0)
        self.assertEqual(1, payload["pages"])
