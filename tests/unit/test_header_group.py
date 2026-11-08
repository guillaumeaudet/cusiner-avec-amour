"""Unit tests for header-section grouping (title / provenance / note)."""

from docbuilder.ir.models import Block, TextRun
from docbuilder.render.header_group import (
    _HEADER_BLANK_PT,
    header_groups,
    header_sections,
)


def test_header_sections_normalizes_source_spacing() -> None:
    """Hand-typed source spacing is zeroed in every header section.

    Paragraph gaps (0/5/6/24pt) and line-spacing overrides (multiples or
    exact point sizes) used to flow through verbatim, so the header's
    rhythm varied from recipe to recipe. All blocks come out with zero
    paragraph spacing and single line spacing; renderers re-apply the
    12pt blank line between sections.
    """
    blocks = [
        Block(
            role="title",
            text="Crêpe du matin",
            space_before_pt=4.0,
            space_after_pt=30.0,
            line_spacing=1.5,
        ),
        Block(
            role="heading_1",
            text="RECETTE DE FLORENCE",
            space_before_pt=24.0,
            space_after_pt=6.0,
            line_spacing_exact_pt=18.0,
        ),
        Block(
            role="body",
            text="Un déjeuner parfait pour les matins pressés.",
            space_before_pt=0.0,
            space_after_pt=12.0,
            line_spacing=1.15,
        ),
    ]
    titles, provenance, notes = header_sections(blocks)
    for group in (titles, provenance, notes):
        for block in group:
            assert block.space_before_pt == 0.0
            assert block.space_after_pt == 0.0
            assert block.line_spacing == 1.0
            assert block.line_spacing_exact_pt is None
    assert [b.text for b in titles] == ["Crêpe du matin"]
    assert [b.text for b in provenance] == ["RECETTE DE FLORENCE"]
    assert [b.text for b in notes] == ["Un déjeuner parfait pour les matins pressés."]


def test_header_groups_normalizes_source_spacing() -> None:
    blocks = [
        Block(role="title", text="Tartinade de goberge", space_after_pt=18.0),
        Block(
            role="body",
            text="RECETTE DE MON AMIE",
            space_before_pt=24.0,
            line_spacing=2.0,
        ),
    ]
    groups = header_groups(blocks)
    for group in groups:
        for block in group:
            assert block.space_before_pt == 0.0
            assert block.space_after_pt == 0.0
            assert block.line_spacing == 1.0
            assert block.line_spacing_exact_pt is None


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
    (notes,) = header_groups(blocks)
    assert [b.text for b in notes] == ["Que du texte."]
    # Spacing is normalized even for a note-only header.
    assert notes[0].space_before_pt == 0.0
    assert notes[0].space_after_pt == 0.0
    assert notes[0].line_spacing == 1.0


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


def test_color_remap_reaches_provenance_in_one_paragraph_header() -> None:
    """A provenance line typed inside the title paragraph (soft line breaks,
    exposed as ``\\n`` within runs) still lands in the provenance section,
    so the color remap reaches it."""
    blocks = [
        Block(
            role="title",
            style_name="Title",
            text="Pâté chinois \naux lentilles\nRECETTE DE GUILLAUME",
            runs=[
                TextRun(text="Pâté chinois ", color="#ff0000"),
                TextRun(text="\n", color="#F75D5D"),
                TextRun(text="aux lentilles", color="#ff0000"),
                TextRun(text="\n", color="#F75D5D"),
                TextRun(text="RECETTE DE GUILLAUME", color="#00ffff"),
                TextRun(text="\n", color="#F75D5D"),
                TextRun(text="Excellente alternative au ", color="#000000"),
                TextRun(text="pâté chinois traditionnel!", color="#000000"),
            ],
        ),
    ]
    (titles, provenance, notes) = header_sections(
        blocks, {"#00ffff": "#02b0b0", "#000000": "#323232"}
    )
    assert [run.text for block in titles for run in block.runs] == [
        "Pâté chinois ",
        "aux lentilles",
    ]
    assert [(run.text, run.color) for block in provenance for run in block.runs] == [
        ("RECETTE DE GUILLAUME", "#02b0b0")
    ]
    assert [(run.text, run.color) for block in notes for run in block.runs if run.text.strip()] == [
        ("Excellente alternative au ", "#000000"),
        ("pâté chinois traditionnel!", "#000000"),
    ]


def test_inline_split_only_touches_blocks_hiding_a_provenance_line() -> None:
    """Multi-line title blocks without a hidden provenance line keep their
    single-block shape (runs and text intact)."""
    block = Block(
        role="title",
        style_name="Title",
        text="Crêpe à\nl'ancienne",
        runs=[
            TextRun(text="Crêpe à\n", color="#ff0000"),
            TextRun(text="l'ancienne", color="#ff0000"),
        ],
    )
    (titles, provenance, notes) = header_sections([block])
    assert [b.text for b in titles] == ["Crêpe à\nl'ancienne"]
    assert provenance == []
    assert notes == []


def test_trailing_soft_break_after_title_piece_is_trimmed() -> None:
    """A ``<w:br/>`` typed after the last title piece renders no blank line.

    The soft break surfaces as ``\\n`` in the run text; left alone it adds
    one blank visible line between the title and the provenance section,
    breaking the uniform 12pt section rhythm. The trimmed run keeps its
    own formatting.
    """
    blocks = [
        Block(
            role="title",
            text="LA TARTE\n",
            runs=[TextRun(text="LA TARTE\n", font_size_pt=28.0, color="#F75D5D")],
        ),
        Block(role="heading_1", text="RECETTE DE FLORENCE"),
    ]
    (titles, provenance) = header_groups(blocks)
    assert [b.text for b in titles] == ["LA TARTE"]
    assert titles[0].runs[0].text == "LA TARTE"
    assert titles[0].runs[0].font_size_pt == 28.0
    assert titles[0].runs[0].color == "#F75D5D"
    assert [b.text for b in provenance] == ["RECETTE DE FLORENCE"]


def test_leading_soft_break_before_provenance_is_trimmed() -> None:
    """A soft break at the head of the provenance block adds no blank line."""
    blocks = [
        Block(role="title", text="Fudge"),
        Block(
            role="body",
            text="\nRECETTE DE MA MÈRE",
            runs=[
                TextRun(text="\n", bold=True),
                TextRun(text="RECETTE DE MA MÈRE", bold=True),
            ],
        ),
    ]
    (_titles, provenance) = header_groups(blocks)
    assert provenance[0].text == "RECETTE DE MA MÈRE"
    assert [(r.text, r.bold) for r in provenance[0].runs] == [("RECETTE DE MA MÈRE", True)]


def test_edge_soft_break_only_blocks_are_dropped() -> None:
    """A block holding only soft-break lines at a section edge disappears."""
    blocks = [
        Block(role="title", text="Fudge"),
        Block(role="body", text="Note."),
        Block(role="body", text="\n\n", runs=[TextRun(text="\n"), TextRun(text="\n")]),
    ]
    (titles, notes) = header_groups(blocks)
    assert [b.text for b in titles] == ["Fudge"]
    assert [b.text for b in notes] == ["Note."]


def test_soft_breaks_inside_a_section_are_kept() -> None:
    """Trailing soft breaks between two title pieces are content, not noise
    at the section edge — only the section's outer edges are trimmed."""
    blocks = [
        Block(
            role="title",
            text="LA TARTE\n",
            runs=[TextRun(text="LA TARTE\n")],
        ),
        Block(role="title", text="AUX POMMES", runs=[TextRun(text="AUX POMMES")]),
    ]
    (titles,) = header_groups(blocks)
    assert [(b.text, b.runs[0].text) for b in titles] == [
        ("LA TARTE\n", "LA TARTE\n"),
        ("AUX POMMES", "AUX POMMES"),
    ]


def test_edge_trimming_does_not_mutate_input_blocks() -> None:
    """Trimmed copies never mutate the caller's blocks."""
    original = Block(
        role="title",
        text="LA TARTE\n",
        runs=[TextRun(text="LA TARTE\n")],
    )
    (titles,) = header_groups([original])
    assert titles[0].text == "LA TARTE"
    assert original.text == "LA TARTE\n"
    assert original.runs[0].text == "LA TARTE\n"
