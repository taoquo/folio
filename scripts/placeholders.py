#!/usr/bin/env python3
"""What counts as an unfilled placeholder, in one place.

A slot is `{{name}}`, and a document is open when the markup it would render
still shows one. That is read from the filled markup rather than from the
substitution, so it is the same thing whichever path filled it: a slot nothing
filled, a slot whose value is blank, and a value that itself looks like a slot
all count. A slot inside a comment never does, because a comment is not
rendered and so never reaches a page.

The two writers decided this for themselves and disagreed. The IR path counted
a slot in a comment as open and let a value containing a slot through; the
legacy path let a blank value through. Both now call the rule here.
"""

from __future__ import annotations

import re

PLACEHOLDER = re.compile(r"\{\{([^{}]*)\}\}", re.DOTALL)

# An unterminated comment runs to the end of the markup, which is how the HTML
# parser reads it, so the rule and the renderer agree on what is not rendered.
COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
COMMENT_PIECE = re.compile(r"(<!--.*?(?:-->|\Z))", re.DOTALL)


def slot_name(name: str) -> str:
    """A slot name reduced to the form two spellings can be compared in."""
    return re.sub(r"\s+", " ", name).strip()


def split_comments(markup: str) -> list[tuple[str, bool]]:
    """Markup cut into (text, is_comment) pieces, in document order.

    A filler substitutes in the pieces that are not comments. A slot written
    inside a comment is a usage note rather than a slot: it takes no value,
    and it does not count as an occurrence when a filler decides which
    numbered value an occurrence takes.
    """
    pieces = COMMENT_PIECE.split(markup)
    return [(piece, index % 2 == 1) for index, piece in enumerate(pieces) if piece]


def open_slots(markup: str) -> list[str]:
    """The names of the slots a reader would still see, in document order, once each."""
    rendered = COMMENT.sub("", markup)
    return list(dict.fromkeys(
        slot_name(match.group(1)) for match in PLACEHOLDER.finditer(rendered)
    ))
