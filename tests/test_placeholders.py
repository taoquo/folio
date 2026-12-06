"""What counts as an unfilled placeholder is decided in one place.

The two writers decided it for themselves and disagreed, so whether a build
was refused depended on which path ran. These tests hold the rule: a slot a
reader would still see, read from the filled markup, with comments left out.
"""

import sys
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from placeholders import open_slots, slot_name, split_comments  # noqa: E402


class OpenSlotTests(TestCase):
    def test_a_slot_left_in_the_markup_is_open(self) -> None:
        self.assertEqual(["TITLE"], open_slots("<h1>{{TITLE}}</h1>"))

    def test_a_slot_in_a_comment_is_not_open(self) -> None:
        # A comment is not rendered, so a slot inside one never reaches a page.
        self.assertEqual([], open_slots("<!-- Usage: replace every {{VAR}} --><p>done</p>"))

    def test_a_slot_after_a_comment_is_still_open(self) -> None:
        self.assertEqual(["VAR"], open_slots("<!-- {{VAR}} --><p>{{VAR}}</p>"))

    def test_an_unterminated_comment_runs_to_the_end(self) -> None:
        # The HTML parser reads it that way, so the rule agrees with the renderer.
        self.assertEqual([], open_slots("<p>done</p><!-- {{VAR}}"))

    def test_a_value_that_looks_like_a_slot_is_open(self) -> None:
        # The value is printed as written, so the reader sees a slot.
        self.assertEqual(
            ["SUBTITLE_SLOT"],
            open_slots("<p>An executive summary on {{SUBTITLE_SLOT}} and quality</p>"),
        )

    def test_single_braces_are_not_a_slot(self) -> None:
        self.assertEqual([], open_slots("<style>a { color: {b} }</style>"))

    def test_names_are_listed_once_in_document_order(self) -> None:
        self.assertEqual(["B", "A"], open_slots("{{B}} {{A}} {{B}} {{A}}"))

    def test_a_name_spanning_lines_is_one_name(self) -> None:
        self.assertEqual(["A SLOT"], open_slots("{{A\n   SLOT}}"))


class SplitTests(TestCase):
    def test_comments_are_kept_as_their_own_pieces(self) -> None:
        self.assertEqual(
            [("<p>a</p>", False), ("<!-- x -->", True), ("<p>b</p>", False)],
            split_comments("<p>a</p><!-- x --><p>b</p>"),
        )

    def test_markup_without_comments_is_one_piece(self) -> None:
        self.assertEqual([("<p>a</p>", False)], split_comments("<p>a</p>"))

    def test_an_unterminated_comment_is_a_piece_to_the_end(self) -> None:
        self.assertEqual(
            [("<p>a</p>", False), ("<!-- x", True)],
            split_comments("<p>a</p><!-- x"),
        )


class SlotNameTests(TestCase):
    def test_a_name_is_reduced_to_one_spacing(self) -> None:
        self.assertEqual("A SLOT", slot_name("  A\n  SLOT "))
