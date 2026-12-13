"""The quote card's rules, checked without a browser.

The seal is the type's hard constraint, so most of this file exists to keep it
from quietly becoming optional: the renderer must emit it, its box must sit in
the corner, and the gate must reject a manifest that moved it.

The second invariant is the writing mode. The page never turns: a horizontal
card is the same 1080x1350 card with its line read across instead of down,
which is what a Latin line needs and what a Chinese couplet may ask for.
"""

import hashlib
import json
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import quote_card  # noqa: E402

CASE = {
    "quote": "门前流水自潺潺，急也向前，缓也向前。",
    "source": "《顺心经》· 佚名",
    "title": "门前流水",
    "art": "water",
    "seal": "向前",
    "slug": "qianmen-liushui",
}

ACROSS_CASE = {
    "quote": "春江潮水连海平，海上明月共潮生。",
    "source": "唐 · 张若虚《春江花月夜》",
    "title": "春江潮水",
    "art": "water",
    "writing": "horizontal",
    "seal": "春江",
    "slug": "chunjiang-chaoshui",
}

LATIN_CASE = {
    "quote": "It is not down on any map; true places never are.",
    "source": "Herman Melville, Moby-Dick (1851)",
    "title": "True Places",
    "art": "water",
    "writing": "horizontal",
    "slug": "true-places",
}


class Faces(unittest.TestCase):
    """The card's two faces ship with the project; a missing file stops a build."""

    def test_both_faces_are_in_the_tree(self):
        self.assertTrue(quote_card.MINCHO_FILE.is_file(), quote_card.MINCHO_FILE)
        self.assertTrue(quote_card.SERIF_FILE.is_file(), quote_card.SERIF_FILE)

    def test_a_missing_face_is_refused_before_rendering(self):
        missing = Path(tempfile.mkdtemp()) / "absent.ttf"
        with unittest.mock.patch.object(quote_card, "MINCHO_FILE", missing):
            with self.assertRaises(FileNotFoundError):
                quote_card.require_faces("zh")
        with unittest.mock.patch.object(quote_card, "SERIF_FILE", missing):
            with self.assertRaises(FileNotFoundError):
                quote_card.require_faces("en")
            quote_card.require_faces("zh")


class QuoteColumns(unittest.TestCase):
    def test_splits_at_punctuation(self):
        self.assertEqual(
            quote_card.split_columns(CASE["quote"]),
            ["门前流水自潺潺，", "急也向前，", "缓也向前。"],
        )

    def test_long_clause_is_split_without_losing_characters(self):
        columns = quote_card.split_columns("一二三四五六七八九十", max_chars=4)
        self.assertEqual("".join(columns), "一二三四五六七八九十")
        self.assertTrue(all(len(c) <= 4 for c in columns))

    def test_type_fits_the_box(self):
        columns = quote_card.split_columns(CASE["quote"])
        size, step = quote_card.quote_type(columns)
        longest = max(len(c) for c in columns)
        self.assertLessEqual(longest * size * (1 + quote_card.QUOTE_TRACKING),
                             quote_card.QUOTE_BOTTOM - quote_card.QUOTE_TOP + 1)
        self.assertGreater(step, size)


class HorizontalSetting(unittest.TestCase):
    def test_a_chinese_line_breaks_at_its_punctuation(self):
        self.assertEqual(quote_card.horizontal_lines(ACROSS_CASE["quote"]),
                         ["春江潮水连海平，", "海上明月共潮生。"])

    def test_a_latin_line_breaks_at_its_own_punctuation(self):
        # The clause is what a reader holds: wrapping the whole sentence lets
        # the measure cut a phrase in half ("true / places never are"). Each
        # clause then wraps at its spaces, which is the browser's job.
        self.assertEqual(quote_card.horizontal_lines(LATIN_CASE["quote"]),
                         ["It is not down on any map;", "true places never are."])
        self.assertEqual(quote_card.horizontal_lines("The rest is silence."),
                         ["The rest is silence."])

    def test_the_clause_break_is_a_real_line_break_in_the_page(self):
        html = quote_card.render_html(ACROSS_CASE)
        self.assertIn("春江潮水连海平，<br>海上明月共潮生。", html)
        self.assertTrue(quote_card.quote_present(html, ACROSS_CASE["quote"], quote_card.HORIZONTAL))

    def test_the_longest_clause_fits_the_measure(self):
        lines = quote_card.horizontal_lines(ACROSS_CASE["quote"])
        size = quote_card.quote_type_horizontal(lines, "zh")
        _, _, width, _ = quote_card.HORIZONTAL.type_area
        widest = max(len(line) for line in lines)
        self.assertLessEqual(widest * size * (1 + 0.04), width + 1)

    def test_the_block_fits_the_type_area(self):
        lines = quote_card.horizontal_lines(LATIN_CASE["quote"])
        size = quote_card.quote_type_horizontal(lines, "en")
        _, _, width, height = quote_card.HORIZONTAL.type_area
        self.assertLessEqual(size, quote_card.HORIZONTAL.quote_max_size)
        self.assertLessEqual(size * quote_card.HORIZONTAL_METRICS["en"]["leading"] * 2, height)
        self.assertLessEqual(size, width)

    def test_a_fitted_size_overrides_the_estimate(self):
        html = quote_card.render_html(ACROSS_CASE, fit_size=72)
        self.assertIn("font-size:72px", html)

    def test_each_language_sets_below_the_page_bound(self):
        # A block set at the page's own bound reads as a poster; each language
        # has a smaller ceiling of its own, so neither takes the page bound.
        self.assertEqual(quote_card.quote_ceiling("zh"), 84)
        self.assertEqual(quote_card.quote_ceiling("en"), 104)
        self.assertLess(quote_card.quote_ceiling("zh"), quote_card.quote_ceiling("en"))
        self.assertLessEqual(quote_card.quote_ceiling("en"),
                             quote_card.HORIZONTAL.quote_max_size)

    def test_the_latin_block_sets_a_measure_narrower_than_its_area(self):
        left, _, width, _ = quote_card.HORIZONTAL.type_area
        measure = int(width * quote_card.HORIZONTAL_METRICS["en"]["measure"])
        self.assertLess(measure, width)
        html = quote_card.render_html(LATIN_CASE)
        self.assertIn(f"width:{measure}px", html)
        self.assertIn(f'data-fit-width="{measure}"', html)

    def test_the_block_is_centred_on_the_paper_above_the_ink(self):
        # A two-line couplet does not hang from the top margin (a void under
        # it) and is not centred in its area either (the card reads low): it
        # sits on the paper above the ink, and a tall block stops at the top.
        geo = quote_card.HORIZONTAL
        self.assertEqual(quote_card.optical_top(244), (quote_card.HORIZONTAL_HORIZON - 244) // 2)
        self.assertGreater(quote_card.optical_top(244), geo.quote_top)
        self.assertEqual(quote_card.optical_top(491), geo.quote_top)
        self.assertEqual(quote_card.optical_top(620), geo.quote_top)
        self.assertEqual(quote_card.optical_top(244) + 244, 572)

    def test_a_placed_block_is_where_the_page_puts_it(self):
        html = quote_card.render_html(ACROSS_CASE, fit_size=84, type_top=328)
        self.assertIn("top:328px", html)
        self.assertNotIn("bottom:490px", html)

    def test_language_follows_the_line(self):
        self.assertEqual(quote_card.language_of(LATIN_CASE["quote"]), "en")
        self.assertEqual(quote_card.language_of(ACROSS_CASE["quote"]), "zh")


class SealContract(unittest.TestCase):
    def test_the_seal_closes_the_corner_the_line_ends_in(self):
        for geo in (quote_card.VERTICAL, quote_card.HORIZONTAL):
            x, y, w, h = geo.seal_box
            self.assertGreaterEqual(w, quote_card.MIN_SEAL_PX)
            self.assertGreaterEqual(h, quote_card.MIN_SEAL_PX)
            edge_gap = x if geo.seal_side == "left" else geo.width - (x + w)
            self.assertLessEqual(edge_gap, quote_card.SEAL_INSET + 24)
            self.assertLessEqual(geo.height - (y + h), quote_card.SEAL_INSET + 24)

    def test_columns_close_on_the_left_and_a_block_on_the_right(self):
        # A vertical card is read right to left, so its last column is the
        # leftmost one and the seal follows the line there.
        left_x, left_y, size, _ = quote_card.VERTICAL.seal_box
        right_x, right_y, _, _ = quote_card.HORIZONTAL.seal_box
        self.assertEqual(left_x, quote_card.SEAL_INSET)
        self.assertEqual(right_x, quote_card.CARD_W - quote_card.SEAL_INSET - size)
        self.assertEqual(left_y, quote_card.CARD_H - quote_card.SEAL_INSET - size)
        self.assertEqual(left_y, right_y)
        self.assertIn(f"left:{left_x}px;top:{left_y}px", quote_card.render_html(CASE))
        self.assertIn(f"left:{right_x}px;top:{right_y}px", quote_card.render_html(LATIN_CASE))

    def test_the_source_takes_the_corner_the_seal_leaves_free(self):
        for case, geo in ((CASE, quote_card.VERTICAL), (LATIN_CASE, quote_card.HORIZONTAL)):
            edge, inset, bottom = geo.source_box
            self.assertNotEqual(edge, geo.seal_side)
            html = quote_card.render_html(case)
            self.assertIn(f"{edge}:{inset}px;bottom:{bottom}px", html)

    def test_seal_characters_default_to_the_last_two(self):
        case = {k: v for k, v in CASE.items() if k != "seal"}
        self.assertEqual(quote_card.seal_text(case), "向前")

    def test_a_latin_seal_carries_the_card_name_in_type(self):
        # A Latin line has no characters to give, and a translated word would
        # read as a logo: the mark takes the case's own name instead.
        case = {k: v for k, v in LATIN_CASE.items() if k != "seal"}
        self.assertEqual(quote_card.seal_lines(case), ("True", "Places"))
        self.assertEqual(quote_card.seal_text(case), "True Places")
        html = quote_card.render_html({**case, "title": "True Places"})
        self.assertIn(">TRUE<", html)
        self.assertIn(">PLACES<", html)
        self.assertIn("Seal: True Places", html)
        self.assertNotIn("印章", html)

    def test_a_latin_seal_can_be_named_by_the_case(self):
        case = {**LATIN_CASE, "seal": "Moby Dick", "title": "Ignored"}
        self.assertEqual(quote_card.seal_lines(case), ("Moby", "Dick"))
        with self.assertRaises(ValueError):
            quote_card.seal_lines({**LATIN_CASE, "title": "", "seal": ""})

    def test_the_split_is_the_one_the_mark_sets_largest(self):
        # Even halves are the tie-break, not the rule: the longest line sets
        # the size, so "Song of / Myself" beats "Song / of Myself".
        self.assertEqual(quote_card._seal_words("Song of Myself"), ("Song of", "Myself"))
        self.assertEqual(quote_card._seal_words("Moby Dick"), ("Moby", "Dick"))
        self.assertEqual(quote_card._seal_words("Silence"), ("Silence",))

    def test_a_latin_card_refuses_a_chinese_seal(self):
        # The mark carries the reader's own script: an English card with a
        # Chinese chop is the wrong hand on the wrong page.
        with self.assertRaises(ValueError):
            quote_card.seal_lines({**LATIN_CASE, "seal": "真境"})

    def test_a_latin_seal_never_leaves_the_mark(self):
        for lines in (("True", "Places"), ("The Rest", "Silence"),
                      ("MOBY-DICK", ""), ("Silence",)):
            lines = tuple(x for x in lines if x)
            body, _ = quote_card._seal_latin(lines, quote_card.SEAL_SIZE)
            self.assertIn("font-size=", body)
            inner = quote_card.SEAL_SIZE - 2 * quote_card.SEAL_PAD
            for piece in body.split("<text")[1:]:
                size = int(piece.split('font-size="')[1].split('"')[0])
                self.assertGreaterEqual(size, quote_card.SEAL_LATIN_MIN)
                self.assertLessEqual(size, quote_card.SEAL_LATIN_MAX)
                longest = max(len(line) for line in lines)
                advance = 0.62 * longest + quote_card.SEAL_LATIN_TRACKING * (longest - 1)
                self.assertLessEqual(size * advance, inner + 1)

    def test_a_name_too_long_for_the_mark_is_refused(self):
        # The floor is a reading floor: below it the mark holds a smear, so the
        # case is stopped and told to name a shorter seal rather than built.
        with self.assertRaises(ValueError):
            quote_card._seal_glyph(("Extraordinary",), quote_card.SEAL_SIZE)
        with self.assertRaises(ValueError):
            quote_card._seal_glyph(("Rest Is Silence",), quote_card.SEAL_SIZE)
        self.assertEqual(quote_card._seal_glyph(("Mo",), quote_card.SEAL_SIZE),
                         quote_card.SEAL_LATIN_MAX)

    def test_render_always_emits_the_seal(self):
        for case in (CASE, ACROSS_CASE, LATIN_CASE):
            for art in quote_card.ART_KINDS:
                html = quote_card.render_html({**case, "art": art})
                self.assertIn("data-folio-seal", html)
                self.assertIn("data-folio-seal-body", html)

    def test_the_seal_stays_cinnabar_under_another_scheme(self):
        for theme in (None, "folio-forest-v1", "folio-slate-v1"):
            html = quote_card.render_html(CASE, theme)
            self.assertIn(f'fill="{quote_card.SEAL_PIGMENT}"', html)


class CardPage(unittest.TestCase):
    def test_the_page_never_turns(self):
        for case in (CASE, ACROSS_CASE, LATIN_CASE):
            html = quote_card.render_html(case)
            self.assertIn(f"size: {quote_card.CARD_W}px {quote_card.CARD_H}px", html)
            self.assertIn(f'viewBox="0 0 {quote_card.CARD_W} {quote_card.CARD_H}"', html)

    def test_a_vertical_card_sets_columns(self):
        html = quote_card.render_html(CASE)
        self.assertIn("writing-mode: vertical-rl", html)
        self.assertNotIn('class="quote-h"', html)

    def test_a_horizontal_card_sets_one_block(self):
        html = quote_card.render_html(ACROSS_CASE)
        self.assertIn('class="quote-h"', html)
        self.assertNotIn("writing-mode: vertical-rl;\n  color", html)

    def test_the_document_language_follows_the_line(self):
        self.assertIn('<html lang="zh-Hans">', quote_card.render_html(ACROSS_CASE))
        self.assertIn('<html lang="en">', quote_card.render_html(LATIN_CASE))

    def test_only_a_latin_card_embeds_the_latin_face(self):
        self.assertIn(quote_card.SERIF, quote_card.render_html(LATIN_CASE))
        self.assertNotIn(quote_card.SERIF, quote_card.render_html(ACROSS_CASE))
        self.assertIn(quote_card.SERIF_FILE.as_uri(), quote_card.render_html(LATIN_CASE))

    def test_the_latin_card_asks_for_a_weight_its_face_declares(self):
        """A weight outside the descriptor's range is synthesised, not drawn.

        The face is variable, so the page picks a point on its axis. The
        descriptor must declare the range that contains that point, or the
        browser fakes the weight instead of interpolating the real one.
        """
        low, high = quote_card.SERIF_WEIGHTS
        self.assertLessEqual(low, quote_card.SERIF_WEIGHT)
        self.assertLessEqual(quote_card.SERIF_WEIGHT, high)
        html = quote_card.render_html(LATIN_CASE)
        self.assertIn(f"font-weight: {low} {high}", html)
        self.assertIn(f"font-weight: {quote_card.SERIF_WEIGHT};", html)

    def test_a_font_face_names_its_family_literally(self):
        """A card is set in the faces it names, not in whatever is installed.

        Chromium drops an @font-face whose family is a var() without a warning,
        so the page then renders in a system font that happens to share the
        name. The descriptors take the literal name; the stack may still use
        the custom property.
        """
        for case in (CASE, LATIN_CASE):
            html = quote_card.render_html(case)
            self.assertNotIn("@font-face { font-family: var(", html)
            self.assertIn(f'@font-face {{ font-family: "{quote_card.MINCHO}"', html)
            self.assertIn(quote_card.MINCHO_FILE.as_uri(), html)

    def test_an_unknown_writing_mode_is_refused(self):
        with self.assertRaises(ValueError):
            quote_card.render_html({**CASE, "writing": "sideways"})

    def test_source_and_every_line_are_set(self):
        for case, geo in ((CASE, quote_card.VERTICAL), (ACROSS_CASE, quote_card.HORIZONTAL),
                          (LATIN_CASE, quote_card.HORIZONTAL)):
            html = quote_card.render_html(case)
            self.assertTrue(quote_card.quote_present(html, case["quote"], geo))
            self.assertIn(case["source"], html)

    def test_unknown_art_is_refused(self):
        with self.assertRaises(ValueError):
            quote_card.render_html({**CASE, "art": "lotus"})


def gate_issues(manifest: dict, html: str) -> list[str]:
    """Write a built directory and run the gate over it.

    The gate reads digests rather than pixels, so the artifacts only have to
    exist and match what the manifest records.
    """
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        case_path = out / "card.yaml"
        case_path.write_text("quote: 门前流水自潺潺\nsource: 《顺心经》\nseal: 向前\n",
                             encoding="utf-8")
        artifacts = {"html": html.encode("utf-8"), "pdf": b"%PDF-1.7\n",
                     "png": b"\x89PNG\r\n\x1a\n", "webp": b"RIFF0000WEBP"}
        manifest = {
            **manifest,
            "digests": {kind: hashlib.sha256(data).hexdigest()
                        for kind, data in artifacts.items()},
            "case": str(case_path),
            "case_digest": hashlib.sha256(case_path.read_bytes()).hexdigest(),
        }
        for kind, data in artifacts.items():
            (out / f"card.{kind}").write_bytes(data)
        (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return quote_card.check(out)


class Gate(unittest.TestCase):
    def _manifest(self, **seal):
        x, y, w, h = quote_card.SEAL_BOX
        return {
            "format": "folio.quote-card/1",
            "quote": CASE["quote"],
            "source": CASE["source"],
            "art": "water",
            "writing": "vertical",
            "language": "zh",
            "page": {"width": quote_card.CARD_W, "height": quote_card.CARD_H,
                     "preview": {"format": "webp", "width": quote_card.WEB_PREVIEW_WIDTH,
                                 "height": 900}},
            "theme": {"paper": "#F6F0EA", "seal": "#B83D2E"},
            "seal": {"chars": "向前", "box": [x, y, w, h], "min_px": quote_card.MIN_SEAL_PX, **seal},
        }

    def _run(self, manifest, html):
        return gate_issues(manifest, html)

    def _horizontal(self, **changes):
        geo = quote_card.HORIZONTAL
        x, y, w, h = geo.seal_box
        ax, ay, aw, ah = geo.type_area
        manifest = {
            **self._manifest(),
            "quote": ACROSS_CASE["quote"],
            "source": ACROSS_CASE["source"],
            "writing": "horizontal",
            "type": {"size": 100, "lines": 2, "line_height": 1.55,
                     "area": list(geo.type_area), "box": [ax, ay + ah - 310, aw, 310]},
            "seal": {"chars": "春江", "box": [x, y, w, h], "min_px": quote_card.MIN_SEAL_PX},
        }
        manifest.update(changes)
        return manifest

    def test_a_conforming_card_passes_the_seal_rules(self):
        html = quote_card.render_html(CASE)
        issues = self._run(self._manifest(), html)
        self.assertEqual([i for i in issues if i.startswith("Q-SEAL")], [])

    def test_a_seal_moved_out_of_the_corner_fails(self):
        html = quote_card.render_html(CASE)
        issues = self._run(self._manifest(box=[40, 40, 84, 84]), html)
        self.assertTrue(any(i.startswith("Q-SEAL-03") for i in issues))
        self.assertTrue(any(i.startswith("Q-SEAL-04") for i in issues))

    def test_a_seal_in_the_wrong_corner_fails(self):
        # The horizontal corner on a vertical card: the mirror of the contract.
        x, y, w, h = quote_card.HORIZONTAL.seal_box
        html = quote_card.render_html(CASE)
        issues = self._run(self._manifest(box=[x, y, w, h]), html)
        self.assertTrue(any(i.startswith("Q-SEAL-03") for i in issues))

    def test_a_shrunken_seal_fails(self):
        html = quote_card.render_html(CASE)
        issues = self._run(self._manifest(box=[900, 1170, 40, 40]), html)
        self.assertTrue(any(i.startswith("Q-SEAL-02") for i in issues))

    def test_a_card_without_the_markup_fails(self):
        html = quote_card.render_html(CASE).replace("data-folio-seal", "data-x")
        issues = self._run(self._manifest(), html)
        self.assertTrue(any(i.startswith("Q-SEAL-01") for i in issues))

    def test_the_quote_must_survive_into_the_page(self):
        html = quote_card.render_html(CASE).replace("缓也向前。", "")
        issues = self._run(self._manifest(), html)
        self.assertTrue(any(i.startswith("Q-TYPE-01") for i in issues))

    def test_a_clause_dropped_from_a_horizontal_card_fails(self):
        html = quote_card.render_html(ACROSS_CASE).replace("海上明月共潮生。", "")
        issues = self._run(self._horizontal(), html)
        self.assertTrue(any(i.startswith("Q-TYPE-01") for i in issues))

    def test_a_horizontal_card_passes_its_own_rules(self):
        issues = self._run(self._horizontal(), quote_card.render_html(ACROSS_CASE))
        self.assertEqual([i for i in issues if i.startswith(("Q-PAGE", "Q-SEAL", "Q-TYPE", "Q-ART"))], [])

    def test_type_that_leaves_its_area_fails(self):
        manifest = self._horizontal()
        manifest["type"]["box"] = [0, 0, 1200, 900]
        issues = self._run(manifest, quote_card.render_html(ACROSS_CASE))
        self.assertTrue(any(i.startswith("Q-TYPE-03") for i in issues))

    def test_a_latin_card_set_vertically_fails(self):
        manifest = {**self._manifest(), "language": "en"}
        issues = self._run(manifest, quote_card.render_html(CASE))
        self.assertTrue(any(i.startswith("Q-TYPE-04") for i in issues))

    def test_a_page_of_the_wrong_size_fails(self):
        manifest = {**self._manifest(), "page": {"width": 1350, "height": 1080}}
        issues = self._run(manifest, quote_card.render_html(CASE))
        self.assertTrue(any(i.startswith("Q-PAGE-01") for i in issues))

    def test_an_unknown_writing_mode_fails_the_page_rule(self):
        issues = self._run({**self._manifest(), "writing": "wide"}, quote_card.render_html(CASE))
        self.assertTrue(any(i.startswith("Q-PAGE-02") for i in issues))


class CaseFile(unittest.TestCase):
    def test_the_official_vertical_case_loads(self):
        case = quote_card.load_case(ROOT / "references" / "fixtures" / "quote" / "qianmen-liushui")
        self.assertEqual(case["slug"], "qianmen-liushui")
        self.assertEqual(case["seal"], "向前")
        self.assertEqual(quote_card.geometry_for(case).writing, "vertical")
        self.assertEqual(quote_card.check_case(case["_source"]), [])

    def test_the_official_horizontal_case_loads(self):
        case = quote_card.load_case(ROOT / "references" / "fixtures" / "quote" / "chunjiang-chaoshui")
        self.assertEqual(quote_card.geometry_for(case).writing, "horizontal")
        self.assertEqual(case["seal"], "春江")
        self.assertEqual(quote_card.check_case(case["_source"]), [])

    def test_the_official_latin_case_loads(self):
        case = quote_card.load_case(ROOT / "references" / "fixtures" / "quote" / "true-places")
        self.assertEqual(case["writing"], "horizontal")
        self.assertEqual(quote_card.seal_text(case), "True Places")
        self.assertEqual(quote_card.check_case(case["_source"]), [])

    def test_a_vertical_case_may_not_hold_a_latin_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "card.yaml"
            path.write_text(
                "quote: It is not down on any map.\nsource: Melville\nseal: 真境\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                quote_card.load_case(path)

    def test_a_case_whose_name_will_not_fit_the_mark_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "card.yaml"
            path.write_text(
                "quote: It is not down on any map.\nsource: Melville\n"
                "writing: horizontal\ntitle: An Extraordinary Name For A Seal\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError) as caught:
                quote_card.load_case(path)
            self.assertIn("shorter `seal:`", str(caught.exception))

    def test_a_case_may_not_ask_for_a_writing_mode_that_does_not_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "card.yaml"
            path.write_text("quote: 一句\nsource: 某人\nwriting: sideways\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                quote_card.load_case(path)


class PublishedCards(unittest.TestCase):
    """Every official case has a published copy, and it is still its case."""

    def test_every_official_case_is_published(self):
        cases = {path.name for path in quote_card.list_cases()}
        published = {path.parent.name for path in quote_card.PUBLISHED.glob("*/manifest.json")}
        self.assertEqual(cases, published)

    def test_every_published_card_passes_its_gate(self):
        for manifest in sorted(quote_card.PUBLISHED.glob("*/manifest.json")):
            with self.subTest(card=manifest.parent.name):
                self.assertEqual(quote_card.check_published(manifest.parent), [])

    def test_a_published_manifest_names_its_case_by_its_place_in_the_repository(self):
        # An absolute path names the machine that built the card, so the gate
        # passed only there and failed in every other checkout.
        for manifest_path in sorted(quote_card.PUBLISHED.glob("*/manifest.json")):
            with self.subTest(card=manifest_path.parent.name):
                record = json.loads(manifest_path.read_text(encoding="utf-8"))["case"]
                self.assertFalse(Path(record).is_absolute(), record)
                self.assertTrue((quote_card.ROOT / record).is_file(), record)

    def test_a_manifest_that_names_another_machine_is_reported(self):
        manifest_path = sorted(quote_card.PUBLISHED.glob("*/manifest.json"))[0]
        with tempfile.TemporaryDirectory() as tmp:
            card = Path(tmp) / manifest_path.parent.name
            card.mkdir()
            for name in ("card.pdf", "card.webp", "manifest.json"):
                (card / name).write_bytes((manifest_path.parent / name).read_bytes())
            manifest = json.loads((card / "manifest.json").read_text(encoding="utf-8"))
            manifest["case"] = "/nonexistent/checkout/" + str(manifest["case"])
            (card / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            issues = quote_card.check_published(card)
        self.assertTrue(any(issue.startswith("Q-CASE-02") for issue in issues), issues)


class CaseRecord(unittest.TestCase):
    """A manifest names its case by its place in the repository."""

    def test_a_case_in_the_repository_is_named_relative_to_it(self):
        case = quote_card.FIXTURES / "true-places" / "card.yaml"
        self.assertEqual("references/fixtures/quote/true-places/card.yaml",
                         quote_card.case_record(case))

    def test_a_record_already_relative_is_left_as_it_is(self):
        record = "references/fixtures/quote/true-places/card.yaml"
        self.assertEqual(record, quote_card.case_record(record))

    def test_a_case_outside_the_repository_keeps_its_absolute_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp) / "card.yaml"
            case.write_text("quote: 一句\nsource: 某人\n", encoding="utf-8")
            self.assertEqual(str(case.resolve()), quote_card.case_record(case))


class WebPreview(unittest.TestCase):
    """A card is drawn about 380 px wide on a page, so the site gets 720 px."""

    def test_the_preview_is_the_page_at_screen_width(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "card.png"
            Image.new("RGB", (quote_card.CARD_W * 2, quote_card.CARD_H * 2),
                      (246, 240, 234)).save(page)
            web = Path(tmp) / "card.webp"
            self.assertEqual(quote_card._web_preview(page, web),
                             (quote_card.WEB_PREVIEW_WIDTH, 900))
            with Image.open(web) as image:
                self.assertEqual(image.size, (quote_card.WEB_PREVIEW_WIDTH, 900))

    def test_a_manifest_without_a_preview_fails(self):
        manifest = Gate("test_a_conforming_card_passes_the_seal_rules")._manifest()
        manifest["page"] = {"width": quote_card.CARD_W, "height": quote_card.CARD_H}
        issues = gate_issues(manifest, quote_card.render_html(CASE))
        self.assertTrue(any(i.startswith("Q-PAGE-03") for i in issues))


class Publication(unittest.TestCase):
    """The tracked copy under `assets/quote/` is what a site reads.

    It cannot carry `card.html`, whose faces are named by absolute file URI,
    so the published manifest is the record of exactly the files that travel.
    """

    def _built(self) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        case_dir = root / "case"
        case_dir.mkdir()
        case_path = case_dir / "card.yaml"
        case_path.write_text("quote: 门前流水自潺潺\nsource: 《顺心经》\nseal: 向前\n",
                             encoding="utf-8")
        built = root / "dist" / "qianmen-liushui"
        built.mkdir(parents=True)
        artifacts = {"html": b"<div data-folio-seal></div>", "pdf": b"%PDF-1.7\n",
                     "png": b"\x89PNG\r\n\x1a\n", "webp": b"RIFF0000WEBP"}
        for kind, data in artifacts.items():
            (built / f"card.{kind}").write_bytes(data)
        x, y, w, h = quote_card.VERTICAL.seal_box
        manifest = {
            "format": "folio.quote-card/1",
            "slug": "qianmen-liushui",
            "quote": "门前流水自潺潺",
            "source": "《顺心经》",
            "art": "water",
            "writing": "vertical",
            "language": "zh",
            "page": {"width": quote_card.CARD_W, "height": quote_card.CARD_H, "scale": 1,
                     "preview": {"format": "webp",
                                 "width": quote_card.WEB_PREVIEW_WIDTH, "height": 900}},
            "type": {"size": 86, "lines": 3, "line_height": 1.0,
                     "area": list(quote_card.VERTICAL.type_area),
                     "box": [610, 176, 330, 770]},
            "seal": {"text": "向前", "box": [x, y, w, h], "contract": [x, y, w, h],
                     "min_px": quote_card.MIN_SEAL_PX},
            "digests": {kind: hashlib.sha256(data).hexdigest()
                        for kind, data in artifacts.items()},
            "case": str(case_path),
            "case_digest": hashlib.sha256(case_path.read_bytes()).hexdigest(),
        }
        (built / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False),
                                             encoding="utf-8")
        return built

    def _published(self) -> Path:
        built = self._built()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        target = Path(tmp.name) / "assets" / "quote" / built.name
        quote_card.publish(built, target)
        return target

    def test_a_published_card_carries_the_page_and_the_image(self):
        target = self._published()
        self.assertEqual(sorted(p.name for p in target.iterdir()),
                         ["card.pdf", "card.webp", "manifest.json"])
        manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(manifest["digests"]), ["pdf", "webp"])

    def test_a_published_card_passes_its_gate_without_the_html(self):
        self.assertEqual(quote_card.check_published(self._published()), [])

    def test_publishing_names_the_case_by_its_place_in_the_repository(self):
        # A card built before the record was portable still publishes a
        # manifest that any checkout can check.
        built = self._built()
        manifest = json.loads((built / "manifest.json").read_text(encoding="utf-8"))
        case = quote_card.FIXTURES / "true-places" / "card.yaml"
        manifest["case"] = str(case)
        manifest["case_digest"] = hashlib.sha256(case.read_bytes()).hexdigest()
        (built / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False),
                                             encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            target = quote_card.publish(built, Path(tmp) / "true-places")
            published = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual("references/fixtures/quote/true-places/card.yaml",
                             published["case"])
            self.assertEqual([], quote_card.check_published(target))

    def test_a_published_card_behind_its_case_fails(self):
        target = self._published()
        manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
        Path(manifest["case"]).write_text("quote: 门后流水\nsource: 某人\nseal: 向后\n",
                                          encoding="utf-8")
        issues = quote_card.check_published(target)
        self.assertTrue(any(i.startswith("Q-CASE-03") for i in issues))

    def test_a_published_image_that_was_touched_fails(self):
        target = self._published()
        with (target / "card.webp").open("ab") as handle:
            handle.write(b"x")
        issues = quote_card.check_published(target)
        self.assertTrue(any(i.startswith("Q-FILE-02") for i in issues))

    def test_publishing_a_card_that_was_never_built_fails(self):
        built = self._built()
        (built / "card.webp").unlink()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                quote_card.publish(built, Path(tmp))


if __name__ == "__main__":
    unittest.main()
