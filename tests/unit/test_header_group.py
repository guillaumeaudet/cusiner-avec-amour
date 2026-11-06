"""Unit tests for header-section grouping (title / provenance / note)."""

from docbuilder.ir.models import Block, TextRun
from docbuilder.render.header_group import _HEADER_BLANK_PT, header_groups, header_sections


def test_title_origin_note_groups() -> None:
    blocks = [
        Block(role="title", text="Crêpe à"),
        Block(role="title", text="l'ancienne"),
        Block(role="heading_1", text="RECETTE DE FLORENCE"),
        Block(role="body", text="Donne environ 20 crêpes."),
    ]
    (titles, provenance, notes) = header_groups(blocks)
    assert [b.text for b in titles] == ["Crêpe à", "l'ancienne"]
    assert [b.text for b in provenance] == ["RECETTE DE FLORENCE"]
    assert [b.text for b in notes] == ["Donne environ 20 crêpes."]


def test_attribution_typed_in_title_style_moves_to_provenance() -> None:
    blocks = [
        Block(role="title", text="Grilled Cheese"),
        Block(role="title", text="Pizza"),
        Block(role="title", text="RECETTE D’ÉDOUARD"),
    ]
    (titles, provenance) = header_groups(blocks)
    assert [b.text for b in titles] == ["Grilled Cheese", "Pizza"]
    assert [b.text for b in provenance] == ["RECETTE D’ÉDOUARD"]


def test_all_caps_name_line_sticks_to_provenance() -> None:
    blocks = [
        Block(role="title", text="Fromage maison"),
        Block(role="body", text="RECETTE DE MON AMIE"),
        Block(role="body", text="BRIGITTE"),
        Block(role="body", text="À faire si vous avez quelqu’un dans la famille."),
    ]
    (_titles, provenance, notes) = header_groups(blocks)
    assert [b.text for b in provenance] == ["RECETTE DE MON AMIE", "BRIGITTE"]
    assert [b.text for b in notes] == ["À faire si vous avez quelqu’un dans la famille."]


def test_name_typed_in_title_style_sticks_to_provenance() -> None:
    blocks = [
        Block(role="title", text="Tartinade de"),
        Block(role="title", text="goberge"),
        Block(role="body", text="RECETTE DE MON AMIE"),
        Block(role="title", text="MONIQUE BRETON"),
        Block(role="body", text="Délicieux avec des Grissol."),
    ]
    (_titles, provenance, notes) = header_groups(blocks)
    assert [b.text for b in provenance] == ["RECETTE DE MON AMIE", "MONIQUE BRETON"]
    assert [b.text for b in notes] == ["Délicieux avec des Grissol."]


def test_lowercase_sentences_break_out_of_provenance() -> None:
    blocks = [
        Block(role="body", text="RECETTE DE PIERRE-LUC"),
        Block(role="body", text="Tirée d’un livre offert à Pierre-Luc."),
    ]
    (provenance, notes) = header_groups(blocks)
    assert [b.text for b in provenance] == ["RECETTE DE PIERRE-LUC"]
    assert [b.text for b in notes] == ["Tirée d’un livre offert à Pierre-Luc."]


def test_no_provenance_falls_through_to_note() -> None:
    blocks = [
        Block(role="title", text="Velouté"),
        Block(role="body", text="Simple et rapide."),
    ]
    (titles, notes) = header_groups(blocks)
    assert [b.text for b in titles] == ["Velouté"]
    assert [b.text for b in notes] == ["Simple et rapide."]


def test_single_note_only_group() -> None:
    blocks = [Block(role="body", text="Que du texte.")]
    assert header_groups(blocks) == ([Block(role="body", text="Que du texte.")],)


def test_header_sections_keeps_empty_sections_in_place() -> None:
    """header_sections exposes each section explicitly (possibly empty)."""
    blocks = [
        Block(role="title", text="Velouté"),
        Block(role="body", text="Simple et rapide."),
    ]
    titles, provenance, notes = header_sections(blocks)
    assert [b.text for b in titles] == ["Velouté"]
    assert provenance == []
    assert [b.text for b in notes] == ["Simple et rapide."]


def test_blank_line_height_is_twelve_points() -> None:
    assert _HEADER_BLANK_PT == 12.0


def test_color_remap_touches_provenance_only() -> None:
    """The remap rewrites provenance run colors; titles and notes stand."""
    blocks = [
        Block(role="title", text="Crêpe à", runs=[TextRun(text="Crêpe à", color="#F75D5D")]),
        Block(
            role="heading_1",
            text="RECETTE DE FLORENCE",
            runs=[TextRun(text="RECETTE DE FLORENCE", color="#F75D5D")],
        ),
        Block(
            role="body",
            text="Donne environ 20 crêpes.",
            runs=[TextRun(text="Donne environ 20 crêpes.", color="#F75D5D")],
        ),
    ]
    (titles, provenance, notes) = header_groups(blocks, {"#f75d5d": "#f75d4d"})
    assert [b.runs[0].color for b in titles] == ["#F75D5D"]
    assert [b.runs[0].color for b in provenance] == ["#f75d4d"]
    assert [b.runs[0].color for b in notes] == ["#F75D5D"]


def test_color_remap_without_table_is_noop() -> None:
    """No remap table keeps every run's source color."""
    blocks = [
        Block(role="title", text="Crêpe à"),
        Block(
            role="heading_1",
            text="RECETTE DE FLORENCE",
            runs=[TextRun(text="RECETTE DE FLORENCE", color="#F75D5D")],
        ),
    ]
    for remap in (None, {}):
        (_titles, provenance) = header_groups(blocks, remap)
        assert provenance[0].runs[0].color == "#F75D5D"


def test_color_remap_unmapped_color_passes_through() -> None:
    """Colors absent from the table are untouched, even on provenance."""
    blocks = [
        Block(role="title", text="Crêpe à"),
        Block(
            role="heading_1",
            text="RECETTE DE FLORENCE",
            runs=[TextRun(text="RECETTE DE FLORENCE", color="#222222")],
        ),
    ]
    (_titles, provenance) = header_groups(blocks, {"#f75d5d": "#f75d4d"})
    assert provenance[0].runs[0].color == "#222222"


def test_color_remap_does_not_mutate_input_blocks() -> None:
    """Remapped copies never mutate the caller's blocks."""
    original = Block(
        role="heading_1",
        text="RECETTE DE FLORENCE",
        runs=[TextRun(text="RECETTE DE FLORENCE", color="#F75D5D")],
    )
    blocks = [Block(role="title", text="Crêpe à"), original]
    (_titles, provenance) = header_groups(blocks, {"#f75d5d": "#f75d4d"})
    assert provenance[0].runs[0].color == "#f75d4d"
    assert original.runs[0].color == "#F75D5D"
