"""Unit tests for the real-font wrap counters in ``text_metrics``.

``wrapped_line_count`` answers the pour question — how many lines a text
wraps to in the installed family the run names — and refuses to answer
(betraying a substituted face's widths) when the family is not installed.
"""

import sys

import pytest

from docbuilder.text_metrics import wrapped_line_count

pytestmark = pytest.mark.skipif(
    sys.platform != "darwin", reason="wrap counts come from CoreText (macOS)"
)


def test_short_line_wraps_to_one() -> None:
    assert wrapped_line_count("Arial", "Battre le lait avec les œufs.", 12.0, 6.8) == 1


def test_long_line_wraps_to_two() -> None:
    text = "C'est possible aussi de les faire à la rhubarbe, il faut juste remplacer " * 2
    assert wrapped_line_count("Arial", text, 12.0, 6.8) > 1


def test_uninstalled_family_answers_none() -> None:
    """A name CoreText would substitute must measure as unmeasurable, not
    as whatever stand-in face's widths."""
    assert wrapped_line_count("Définitivement Pas Une Police Réelle", "eau", 12.0, 6.8) is None


def test_missing_name_answers_none() -> None:
    assert wrapped_line_count(None, "eau", 12.0, 6.8) is None


def test_installed_family_matches_shared_wrap_core() -> None:
    """The name-based counter shares the engine wrap the data-based one
    uses — same advances, same greedy wrap, same answer."""
    from docbuilder.text_metrics import (
        _advances_at_size,
        _core_text_font_by_name,
        _glyph_advances_pt,
        _wrap_lines,
    )

    text, size, width = "Battre le lait avec les œufs.", 12.0, 6.8
    advances = _glyph_advances_pt(_core_text_font_by_name("Arial"), text)
    assert wrapped_line_count("Arial", text, size, width) == _wrap_lines(
        _advances_at_size(advances, size), text, width * 72.0
    )
