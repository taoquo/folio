"""The geometry gate measures the page, not the template that produced it.

A template can be right and a document can still print a word off the paper,
because what overflows is the content. These tests build the defects directly
on a page rather than through a template, so the measurement is pinned to the
thing it claims to read.
"""

import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import artifact_inspector as ai  # noqa: E402
import pdf_geometry as pg  # noqa: E402

NEEDS_POPPLER = skipUnless(shutil.which("pdftotext"), "word geometry is read with Poppler")


def _word(text: str, x_min: float, y_min: float, x_max: float, y_max: float) -> ai.Word:
    return ai.Word(text, x_min, y_min, x_max, y_max)


def _pdf(path: Path, body: str) -> Path:
    from weasyprint import HTML

    HTML(string=f"<html><body>{body}</body></html>").write_pdf(str(path))
    return path


class CollisionTests(TestCase):
    def test_a_word_under_another_word_is_a_collision(self) -> None:
        words = [
            _word("dictionary:", 345.7, 93.0, 401.6, 107.4),
            _word("scratch.", 348.4, 93.0, 388.5, 107.4),
        ]
        found = pg._collisions(words)
        self.assertEqual(1, len(found))
        under, over, share = found[0]
        self.assertEqual("dictionary:", under.text)
        self.assertEqual("scratch.", over.text)
        self.assertGreaterEqual(share, 0.99)

    def test_the_pair_is_found_whatever_order_the_words_arrive_in(self) -> None:
        first = _word("dictionary:", 345.7, 93.0, 401.6, 107.4)
        second = _word("scratch.", 348.4, 93.0, 388.5, 107.4)
        self.assertEqual(1, len(pg._collisions([first, second])))
        self.assertEqual(1, len(pg._collisions([second, first])))
        self.assertEqual(1, len(pg._collisions([second, _word("far", 10, 400, 40, 414), first])))

    def test_words_side_by_side_do_not_collide(self) -> None:
        # Kerning and side bearings make neighbours touch by a fraction of a point.
        words = [
            _word("Three", 51.0, 100.0, 81.0, 114.0),
            _word("days", 80.7, 100.0, 105.0, 114.0),
        ]
        self.assertEqual([], pg._collisions(words))

    def test_two_lines_with_tight_leading_do_not_collide(self) -> None:
        # A descender box reaching into the next line's ascender box by a point
        # is a tight line height, not text on text.
        words = [
            _word("above", 51.0, 100.0, 90.0, 114.0),
            _word("below", 51.0, 113.0, 90.0, 127.0),
        ]
        self.assertEqual([], pg._collisions(words))

    def test_the_threshold_separates_a_brushed_word_from_a_covered_one(self) -> None:
        # The smaller word is 10 x 10 pt. Overlapped by 3 x 10 pt it shares 30%,
        # which is under the threshold; by 5 x 10 pt it shares 50%, which is over.
        small = _word("small", 100.0, 100.0, 110.0, 110.0)
        brushed = _word("large", 107.0, 100.0, 130.0, 110.0)
        self.assertEqual([], pg._collisions([brushed, small]))

        covered = _word("large", 105.0, 100.0, 130.0, 110.0)
        found = pg._collisions([covered, small])
        self.assertEqual(1, len(found))
        self.assertEqual("small", found[0][0].text)
        self.assertAlmostEqual(0.5, found[0][2], places=6)


@NEEDS_POPPLER
class MeasureTests(TestCase):
    def test_a_clean_page_has_no_defect(self) -> None:
        with TemporaryDirectory() as raw:
            pdf = _pdf(Path(raw) / "clean.pdf", "<p>Three days to half a day.</p>")
            report = pg.measure(pdf)
        self.assertTrue(report.ok, report.defects)
        self.assertEqual(1, report.pages)
        self.assertGreater(report.words, 0)
        self.assertIsNotNone(report.ink[0])

    def test_a_word_past_the_page_edge_is_reported(self) -> None:
        # A4 is 595.28 pt wide and WeasyPrint's default page margin is 75px, so the
        # content area starts at 56.25pt: the word starts at 536pt and may not wrap.
        body = (
            '<div style="position:absolute; left:480pt; top:100pt;'
            ' white-space:nowrap; font:20pt serif">OVERFLOWING</div>'
        )
        with TemporaryDirectory() as raw:
            pdf = _pdf(Path(raw) / "over.pdf", body)
            report = pg.measure(pdf)
        self.assertFalse(report.ok)
        self.assertEqual(1, len(report.defects))
        defect = report.defects[0]
        self.assertEqual("page-overflow", defect.kind)
        self.assertEqual(1, defect.page)
        # The clip is moved off the page, so the word is measured whole rather
        # than cut at the edge.
        self.assertEqual("OVERFLOWING", defect.text)
        self.assertIn("past the page edge", defect.detail)

    def test_a_word_entirely_past_the_page_edge_is_reported(self) -> None:
        # Poppler drops a word that lies wholly outside the page, so a reading
        # clipped to the page cannot see it: a table column past the paper was
        # absent from the measurement, and the page was reported clean.
        places = {
            "right": "left:700pt; top:100pt",
            "left": "left:-200pt; top:100pt",
            "above": "left:100pt; top:-300pt",
            "below": "left:100pt; top:1200pt",
        }
        for side, position in places.items():
            with self.subTest(side=side):
                body = (
                    f'<div style="position:absolute; {position};'
                    ' white-space:nowrap; font:20pt serif">FAR SIDE</div>'
                )
                with TemporaryDirectory() as raw:
                    report = pg.measure(_pdf(Path(raw) / "far.pdf", body))
                self.assertIsNone(report.error)
                self.assertEqual(2, report.words)
                self.assertEqual({"FAR", "SIDE"}, {defect.text for defect in report.defects})
                self.assertTrue(all(d.kind == "page-overflow" for d in report.defects))

    def test_a_table_column_past_the_paper_is_reported(self) -> None:
        # A 900pt table on A4: the third column lies wholly past the page.
        body = (
            '<table style="width:900pt; table-layout:fixed; font:12pt serif">'
            "<tr><td>first column</td><td>second column</td><td>third column</td></tr>"
            "</table>"
        )
        with TemporaryDirectory() as raw:
            report = pg.measure(_pdf(Path(raw) / "table.pdf", body))
        self.assertIsNone(report.error)
        past = {defect.text for defect in report.defects if defect.kind == "page-overflow"}
        self.assertIn("third", past)
        self.assertIn("column", past)

    def test_a_rotated_page_is_measured_as_it_is_displayed(self) -> None:
        # Poppler reports a page's unrotated size and its words in the turned
        # frame. Measured against the wrong one, every word on a turned page
        # reads as off the paper.
        from pypdf import PdfReader, PdfWriter

        clean = "<p>Three days to half a day.</p>"
        far = clean + (
            '<div style="position:absolute; left:700pt; top:100pt;'
            ' white-space:nowrap; font:20pt serif">FAR RIGHT</div>'
        )
        for angle in (0, 90, 180, 270):
            for label, body, expected in (("clean", clean, set()), ("far", far, {"FAR", "RIGHT"})):
                with self.subTest(angle=angle, page=label):
                    with TemporaryDirectory() as raw:
                        pdf = _pdf(Path(raw) / "page.pdf", body)
                        if angle:
                            reader, writer = PdfReader(str(pdf)), PdfWriter()
                            for page in reader.pages:
                                writer.add_page(page).rotate(angle)
                            turned = Path(raw) / "turned.pdf"
                            with turned.open("wb") as handle:
                                writer.write(handle)
                            pdf = turned
                        report = pg.measure(pdf)
                    self.assertIsNone(report.error)
                    width, height = report.page_sizes[0]
                    if angle in (90, 270):
                        self.assertGreater(width, height)
                    else:
                        self.assertLess(width, height)
                    self.assertEqual(expected, {defect.text for defect in report.defects})

    def test_text_under_text_is_reported(self) -> None:
        body = (
            '<span style="position:absolute; left:100pt; top:100pt; font:12pt serif">dictionary:</span>'
            '<span style="position:absolute; left:106pt; top:100pt; font:12pt serif">scratch.</span>'
        )
        with TemporaryDirectory() as raw:
            pdf = _pdf(Path(raw) / "under.pdf", body)
            report = pg.measure(pdf)
        self.assertFalse(report.ok)
        self.assertTrue(any(d.kind == "collision" for d in report.defects), report.defects)

    def test_a_page_without_text_is_measured_and_clean(self) -> None:
        with TemporaryDirectory() as raw:
            pdf = _pdf(Path(raw) / "blank.pdf", "<div style='height:200pt'></div>")
            report = pg.measure(pdf)
        self.assertTrue(report.ok)
        self.assertEqual([None], report.ink)

    def test_a_pdf_that_cannot_be_read_does_not_pass(self) -> None:
        report = pg.measure(Path("/nonexistent/folio.pdf"))
        self.assertFalse(report.ok)
        self.assertIsNotNone(report.error)
        self.assertIn("error", report.to_json())

    def test_the_report_serialises_and_renders(self) -> None:
        with TemporaryDirectory() as raw:
            pdf = _pdf(Path(raw) / "clean.pdf", "<p>Three days to half a day.</p>")
            report = pg.measure(pdf)
        json.dumps(report.to_json())
        self.assertIn("OK:", pg.render_text(report))


class AgreementTests(TestCase):
    """The widened copy is trusted only when it reads the same page as the original.

    The gate measures a copy of the PDF with its page boxes enlarged, because
    Poppler drops a word that lies outside the page. If that copy read anything
    other than the same page with its clip moved, the measurement would be of
    something else, so the two readings are compared before either is used.
    """

    WIDTH, HEIGHT = 595.28, 841.89

    def test_the_same_reading_agrees(self) -> None:
        words = [_word("Three", 62.25, 68.25, 90.23, 81.54), _word("days", 93.23, 68.25, 115.23, 81.54)]
        self.assertTrue(pg._agrees(words, list(words), self.WIDTH, self.HEIGHT))

    def test_a_hundredth_of_a_point_agrees(self) -> None:
        # Poppler prints two decimals, and a coordinate that lands on the
        # rounding boundary can print a hundredth either way.
        first = [_word("be", 412.22, 394.41, 424.81, 409.49)]
        second = [_word("be", 412.23, 394.41, 424.81, 409.49)]
        self.assertTrue(pg._agrees(first, second, self.WIDTH, self.HEIGHT))

    def test_a_word_cut_at_the_page_edge_agrees(self) -> None:
        whole = [_word("OVERFLOWING", 536.0, 68.25, 620.0, 81.54)]
        cut = [_word("OVERF", 536.0, 68.25, 595.0, 81.54)]
        self.assertTrue(pg._agrees(cut, whole, self.WIDTH, self.HEIGHT))

    def test_a_word_read_as_two_agrees(self) -> None:
        whole = [_word("SET", 381.47, 169.59, 391.51, 176.22)]
        two = [
            _word("SE", 381.47, 169.59, 387.99, 176.22),
            _word("T", 388.49, 169.59, 391.51, 176.22),
        ]
        self.assertTrue(pg._agrees(two, whole, self.WIDTH, self.HEIGHT))

    def test_text_past_the_page_is_absent_from_the_clipped_reading_by_design(self) -> None:
        widened = [_word("FAR", 700.0, 68.25, 736.0, 81.54)]
        self.assertTrue(pg._agrees([], widened, self.WIDTH, self.HEIGHT))

    def test_a_word_the_widened_reading_lacks_is_refused(self) -> None:
        clipped = [_word("Three", 62.25, 68.25, 90.23, 81.54)]
        self.assertFalse(pg._agrees(clipped, [], self.WIDTH, self.HEIGHT))

    def test_a_word_the_widened_reading_adds_on_the_page_is_refused(self) -> None:
        widened = [_word("Three", 62.25, 68.25, 90.23, 81.54)]
        self.assertFalse(pg._agrees([], widened, self.WIDTH, self.HEIGHT))

    def test_a_word_the_widened_reading_moves_is_refused(self) -> None:
        clipped = [_word("Three", 62.25, 68.25, 90.23, 81.54)]
        moved = [_word("Three", 362.25, 68.25, 390.23, 81.54)]
        self.assertFalse(pg._agrees(clipped, moved, self.WIDTH, self.HEIGHT))


class ShowsTextTests(TestCase):
    """Whether a page puts text on the paper is read from its content streams."""

    @staticmethod
    def _operations(data: bytes):
        from pypdf.generic import ContentStream

        stream = ContentStream(None, None)
        stream.set_data(data)
        return stream.operations

    def test_a_string_shown_with_Tj_is_text(self) -> None:
        self.assertTrue(pg._shows_text(self._operations(b"BT /F1 12 Tf (Three days) Tj ET")))

    def test_a_string_shown_with_TJ_is_text(self) -> None:
        self.assertTrue(pg._shows_text(self._operations(b"BT /F1 12 Tf [(Three) -20 (days)] TJ ET")))

    def test_a_string_shown_with_a_quote_operator_is_text(self) -> None:
        self.assertTrue(pg._shows_text(self._operations(b"BT /F1 12 Tf (Three days) ' ET")))

    def test_an_empty_string_is_not_text(self) -> None:
        self.assertFalse(pg._shows_text(self._operations(b"BT /F1 12 Tf () Tj ET")))
        self.assertFalse(pg._shows_text(self._operations(b"BT /F1 12 Tf [() -20 ()] TJ ET")))

    def test_the_letters_of_an_operator_inside_a_string_are_not_an_operator(self) -> None:
        # A search for `Tj` in the bytes would call this text. The parser reads
        # `(Tj)` as a string and `Q` as the operator, so nothing is shown.
        self.assertFalse(pg._shows_text(self._operations(b"q (Tj) Q")))

    def test_a_stream_that_draws_no_string_is_not_text(self) -> None:
        self.assertFalse(pg._shows_text(self._operations(b"1 0 0 1 10 20 cm 0 0 100 50 re f")))

    def test_text_drawn_through_a_form_is_text(self) -> None:
        from pypdf import PdfReader, PdfWriter
        from pypdf.generic import (
            ArrayObject,
            DecodedStreamObject,
            DictionaryObject,
            NameObject,
            NumberObject,
        )

        writer = PdfWriter()
        page = writer.add_blank_page(width=595.28, height=841.89)
        form = DecodedStreamObject()
        form.set_data(b"BT /F1 12 Tf (Hello) Tj ET")
        form[NameObject("/Type")] = NameObject("/XObject")
        form[NameObject("/Subtype")] = NameObject("/Form")
        form[NameObject("/BBox")] = ArrayObject(
            [NumberObject(0), NumberObject(0), NumberObject(200), NumberObject(50)]
        )
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/XObject"): DictionaryObject({
                NameObject("/Fm1"): writer._add_object(form),
            }),
        })
        content = DecodedStreamObject()
        content.set_data(b"q /Fm1 Do Q")
        page[NameObject("/Contents")] = writer._add_object(content)

        with TemporaryDirectory() as raw:
            pdf = Path(raw) / "form.pdf"
            with pdf.open("wb") as handle:
                writer.write(handle)
            reader = PdfReader(str(pdf))
        self.assertTrue(pg._page_shows_text(reader.pages[0], reader))


@NEEDS_POPPLER
class UnreadableTextTests(TestCase):
    """A page that puts text on the paper and yields no word is not a blank page.

    A reader that answers with nothing -- a stub on the path, or a font Poppler
    cannot map -- leaves the gate with no words to measure, and a page with no
    words has no defect. So the gate asks the page whether it draws text, and
    treats the difference as a failure to read rather than as a clean page.
    """

    NOTHING = ([[]], [(595.28, 841.89)])

    def _measure_with_a_reader_that_returns_nothing(self, body: str):
        with TemporaryDirectory() as raw:
            pdf = _pdf(Path(raw) / "page.pdf", body)
            with mock.patch.object(pg, "words_by_page", return_value=self.NOTHING):
                return pg.measure(pdf)

    def test_a_text_page_read_as_empty_does_not_pass(self) -> None:
        report = self._measure_with_a_reader_that_returns_nothing("<p>Three days to half a day.</p>")
        self.assertFalse(report.ok)
        self.assertIn("no word was read", report.error or "")

    def test_a_page_that_draws_no_text_is_still_a_page_without_text(self) -> None:
        report = self._measure_with_a_reader_that_returns_nothing("<div style='height:200pt'></div>")
        self.assertIsNone(report.error)
        self.assertTrue(report.ok)
        self.assertEqual([None], report.ink)


@NEEDS_POPPLER
class PublishedExampleTests(TestCase):
    def test_every_built_example_passes_the_gate(self) -> None:
        # Nothing is asserted on a clean checkout, where no example is built.
        # Where examples exist, the gate is the one that every one of them
        # passes -- that is what makes the content fixes a fix and not a patch.
        examples = sorted((ROOT / "assets" / "examples").glob("*.pdf"))
        if not examples:
            self.skipTest("no built examples in assets/examples")
        for pdf in examples:
            with self.subTest(example=pdf.name):
                report = pg.measure(pdf)
                self.assertTrue(report.ok, [d.to_json() for d in report.defects])
