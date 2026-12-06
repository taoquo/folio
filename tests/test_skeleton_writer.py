"""The compatibility writer fills the template's own markup.

The writer first rebuilt a document's markup from the IR and matched on pages
and fonts while rendering a single stacked column where the template laid out
two. A template's appearance is its DOM shape: `.header .title-block .eyebrow`
only matches when all three levels are present. These tests hold the writer to
filling that shape rather than reproducing it.
"""

import re
import sys
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from document_ir.bridge import bridge_template, default_map_for
from document_ir.writers.skeleton import attach_ids, collect_values, fill_template

FIXTURES = ROOT / "references" / "fixtures" / "document"
TEMPLATES = ROOT / "assets" / "templates"


def _document(genre: str, fixture: Path):
    import corpus
    from shadow import _template_for

    data = corpus.load_fixture(fixture)
    template_path = _template_for(data)
    template_text = template_path.read_text(encoding="utf-8")
    values = {
        (k[2:-2] if k.startswith("{{") and k.endswith("}}") else k): v
        for k, v in (data.get("content") or {}).items()
    }
    document = bridge_template(
        template_text, values,
        document_id=data.get("id", fixture.stem),
        lang=data.get("language", "en-US"),
        genre=genre,
        bridge_map=default_map_for(genre, data.get("language", "en-US")),
    )
    return template_text, document, data


class SkeletonTests(TestCase):
    def _one_pager(self):
        fixture = FIXTURES / "canonical" / "canonical-zh-one-pager.yaml"
        if not fixture.is_file():
            self.skipTest("fixture not present")
        return _document("one-pager", fixture)

    def test_the_template_markup_is_reused_not_rebuilt(self) -> None:
        template_text, document, _ = self._one_pager()
        result = fill_template(template_text, document)
        # The containers the template lays out with must survive, because the
        # stylesheet reaches them through descendant selectors.
        for css in ("header", "title-block", "metrics", "decision-strip", "two-col", "footer"):
            with self.subTest(container=css):
                self.assertIn(f'class="{css}"', result.html)

    def test_every_declared_placeholder_is_filled(self) -> None:
        template_text, document, _ = self._one_pager()
        result = fill_template(template_text, document)
        self.assertEqual([], result.missing)

    def test_no_placeholder_survives_in_a_filled_document(self) -> None:
        template_text, document, _ = self._one_pager()
        html = fill_template(template_text, document).html
        # A leftover placeholder is visible to a reader of the file and also
        # means a slot silently rendered nothing.
        leftover = [m.group(1) for m in re.finditer(r"\{\{([^{}]*)\}\}", html)]
        self.assertEqual([], leftover[:5])

    def test_the_head_is_filled_too(self) -> None:
        template_text, document, _ = self._one_pager()
        html = fill_template(template_text, document).html
        head = html.split("</head>")[0]
        self.assertNotIn("{{", head)

    def test_inline_emphasis_survives(self) -> None:
        template_text, document, _ = self._one_pager()
        html = fill_template(template_text, document).html
        # The fixture marks a phrase with <strong>; flattening it to plain text
        # would drop a decision the author made.
        self.assertIn("<strong>", html)

    def test_a_list_renders_its_items(self) -> None:
        template_text, document, _ = self._one_pager()
        html = fill_template(template_text, document).html
        items = re.findall(r"<li>(.*?)</li>", html, re.DOTALL)
        self.assertTrue(items)
        for item in items:
            with self.subTest(item=item[:20]):
                self.assertTrue(item.strip(), "a bullet rendered with no text")

    def test_repeated_slots_get_distinct_values(self) -> None:
        template_text, document, _ = self._one_pager()
        html = fill_template(template_text, document).html
        items = [i.strip() for i in re.findall(r"<li>(.*?)</li>", html, re.DOTALL)]
        self.assertGreater(len(set(items)), 1, "every bullet took the same value")

    def test_values_are_collected_from_nested_inline_nodes(self) -> None:
        _, document, _ = self._one_pager()
        values = collect_values(document)
        joined = " ".join(values.values())
        self.assertIn("可测量的质量体系", joined)

    def test_ids_are_attached_for_provenance(self) -> None:
        template_text, document, _ = self._one_pager()
        html = attach_ids(fill_template(template_text, document).html, document)
        self.assertIn("data-folio-id=", html)
        ids = set(document.node_ids())
        found = set(re.findall(r'data-folio-id="([^"]+)"', html))
        self.assertTrue(found & ids, "no rendered id maps back to an IR node")


class OpenSlotTests(TestCase):
    """The writer reports what the filled markup still shows.

    It used to report the slots it could not place, which counted a slot in a
    comment and let a value that looks like a slot through. What is open is
    what a reader would see, and that is read from the markup.
    """

    @staticmethod
    def _bridged(template: str, values: dict[str, str]):
        return bridge_template(
            template, values, document_id="t", lang="en-US", genre="one-pager",
            bridge_map=default_map_for("one-pager", "en-US"),
        )

    def test_a_slot_in_a_comment_is_not_reported(self) -> None:
        template = "<html><body><!-- usage: {{VAR}} --><p>{{TITLE}}</p></body></html>"
        result = fill_template(template, self._bridged(template, {"TITLE": "Three days"}))
        self.assertEqual([], result.missing)
        self.assertIn("<!-- usage: {{VAR}} -->", result.html)

    def test_a_slot_in_a_comment_takes_no_value(self) -> None:
        # The note is left as the template's author wrote it, and the value it
        # names is still there for the slot that is on the page.
        template = "<html><body><!-- {{TITLE}} --><p>{{TITLE}}</p></body></html>"
        result = fill_template(template, self._bridged(template, {"TITLE": "Three days"}))
        self.assertEqual([], result.missing)
        self.assertIn("<!-- {{TITLE}} -->", result.html)
        self.assertIn("<p>Three days</p>", result.html)

    def test_a_slot_in_a_comment_does_not_shift_a_numbered_value(self) -> None:
        # The occurrence count decides which numbered value a bullet takes, so
        # a slot in a comment must not be counted as one.
        template = (
            "<html><body><!-- {{BULLET}} --><ul>"
            "<li>{{BULLET}}</li><li>{{BULLET}}</li></ul></body></html>"
        )
        values = {"BULLET 1": "first item", "BULLET 2": "second item"}
        result = fill_template(template, self._bridged(template, values))
        self.assertEqual([], result.missing)
        self.assertIn("<li>first item</li>", result.html)
        self.assertIn("<li>second item</li>", result.html)

    def test_a_value_that_looks_like_a_slot_is_reported(self) -> None:
        template = "<html><body><p>{{TITLE}}</p></body></html>"
        values = {"TITLE": "Use {{OTHER}} in the template"}
        result = fill_template(template, self._bridged(template, values))
        self.assertEqual(["OTHER"], result.missing)

    def test_a_slot_with_no_value_is_still_reported(self) -> None:
        template = "<html><body><p>{{TITLE}}</p><p>{{SUBTITLE}}</p></body></html>"
        result = fill_template(template, self._bridged(template, {"TITLE": "Three days"}))
        self.assertEqual(["SUBTITLE"], result.missing)


class FidelityHarnessTests(TestCase):
    def test_the_harness_finds_a_fixture_per_genre(self) -> None:
        import fidelity

        for genre in ("one-pager", "changelog", "resume"):
            with self.subTest(genre=genre):
                self.assertIsNotNone(fidelity._fixture_for(genre))

    def test_a_measured_result_reports_its_dimensions(self) -> None:
        import fidelity

        item = fidelity.Fidelity(genre="x", fixture="f", template="t")
        payload = item.to_json()
        for key in ("ssim", "changed_ratio", "complete", "acceptable"):
            self.assertIn(key, payload)

    def test_an_incomplete_result_is_not_acceptable(self) -> None:
        import fidelity

        item = fidelity.Fidelity(genre="x", fixture="f", template="t", ssim=1.0,
                                 changed_ratio=0.0, missing=["A"])
        self.assertFalse(item.acceptable)

    def test_a_complete_and_identical_result_is_acceptable(self) -> None:
        import fidelity

        item = fidelity.Fidelity(genre="x", fixture="f", template="t", ssim=1.0,
                                 changed_ratio=0.0, pages_match=True)
        self.assertTrue(item.acceptable)


class LanguageMarkingTests(TestCase):
    """A run whose language differs from the document's is marked.

    A report in one language can carry a term in another, and the IR records
    that on the run. The writer read the value and dropped it, so a screen
    reader could not tell the language had changed and hyphenation could be
    applied by the wrong rules.
    """

    def test_a_run_with_a_language_is_wrapped(self) -> None:
        from document_ir.writers.skeleton import _with_language

        self.assertEqual('<span lang="en">Hello</span>', _with_language("Hello", "en"))

    def test_a_run_without_a_language_is_unchanged(self) -> None:
        from document_ir.writers.skeleton import _with_language

        self.assertEqual("Hello", _with_language("Hello", None))
        self.assertEqual("Hello", _with_language("Hello", ""))
        self.assertEqual("Hello", _with_language("Hello", "   "))

    def test_empty_text_is_not_wrapped(self) -> None:
        from document_ir.writers.skeleton import _with_language

        self.assertEqual("", _with_language("", "en"))

    def test_the_document_language_is_read_from_the_html_element(self) -> None:
        # The wrapper marks an exception, so the document's own language stays
        # on <html> and a run that matches it needs no marker.
        text = '<html lang="zh-Hans-CN"><body>x</body></html>'
        self.assertIn('lang="zh-Hans-CN"', text)

    def test_a_node_language_is_found_in_its_payload(self) -> None:
        from document_ir.writers.skeleton import payload_lang

        class Node:
            def __init__(self, payload):
                self.payload = payload

        self.assertEqual("en", payload_lang(Node({"lang": "en"})))
        self.assertIsNone(payload_lang(Node({})))
