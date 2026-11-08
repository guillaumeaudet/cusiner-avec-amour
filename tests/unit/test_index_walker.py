"""Unit tests for the INDEX-driven BookTree builder."""

from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt as DocxPt
from docx.shared import RGBColor as DocxRGB

from docbuilder.config import Config, SourceConfig
from docbuilder.ingest.index_walker import (
    IndexFlowLine,
    IndexRun,
    _build_book_tree,
    read_index,
    read_index_flow,
    walk_index,
)
from docbuilder.ingest.title_match import pair_score
from docbuilder.render.toc_index import (
    _ENTRY_BLACK,
    _ENTRY_BULLET,
    _bulletize_entry_runs,
    _normalize_entry_runs,
    _uniform_section_indent,
    override_line_fonts,
)
from tests.integration import _write_docx, write_index_docx


def _make_corpus_and_index(tmp_path: Path):
    recettes = tmp_path / "Recettes"
    plats = recettes / "Plats"
    desserts = recettes / "Desserts"
    plats.mkdir(parents=True)
    desserts.mkdir(parents=True)
    _write_docx(plats / "Poulet roti.docx", "Poulet rôti", ["Sel"], ["Cuire"])
    _write_docx(plats / "Boeuf.docx", "Boeuf", [], ["Griller"])
    _write_docx(plats / "Orphan.docx", "Orphelin", [], ["Rien"])
    _write_docx(desserts / "Mousse.docx", "Mousse", ["Chocolat"], ["Battre"])
    _write_docx(desserts / "Tarte.docx", "Tarte", ["Pommes"], ["Cuire"])
    index = tmp_path / "INDEX.docx"
    write_index_docx(
        index,
        [
            ("PLATS", ["POULET RÔTI", "BOEUF"]),
            (None, []),
            ("DOUCEURS", ["MOUSSE", "TARTE", "GATEAU FANTOME"]),
            ("EMPTY", []),
        ],
    )
    return recettes, index


def test_read_index_tracks_sections_in_order(tmp_path: Path) -> None:
    _, index = _make_corpus_and_index(tmp_path)
    sections = read_index(index)
    names = [section.name for section in sections]
    # Entry-free headings (EMPTY) are chapters and produce no section.
    assert names == ["PLATS", "DOUCEURS"]
    # Numbering prefixes are stripped; entries stay in index order.
    assert sections[0].entries == ["POULET RÔTI", "BOEUF"]
    assert sections[1].entries == ["MOUSSE", "TARTE", "GATEAU FANTOME"]
    # No chapter heading (an entry-free heading) precedes either section.
    assert [section.chapter for section in sections] == ["", ""]


def test_read_index_ignores_document_title(tmp_path: Path) -> None:
    _, index = _make_corpus_and_index(tmp_path)
    all_titles = [t for section in read_index(index) for t in section.entries]
    assert not any("INDEX DES RECETTES" in t for t in all_titles)


def test_read_index_carries_chapters(tmp_path: Path) -> None:
    """An entry-free heading becomes the chapter of the sections after it.

    The chapter persists across sibling sections (PÂTES… POULET all sit
    under PLATS PRINCIPAUX) until the next entry-free heading (DESSERTS)
    replaces it — and a section that follows the last chapter keeps
    inheriting it (BONUS under DOUCEURS), which ``[section_chapters]``
    overrides.
    """
    index = tmp_path / "INDEX.docx"
    recettes = tmp_path / "Recettes"
    recettes.mkdir()
    for stem, title in [("Roti", "POULET RÔTI"), ("Mousse", "MOUSSE"), ("Crepes", "CRÊPES")]:
        _write_docx(recettes / f"{stem}.docx", title.title(), [], [])
    write_index_docx(
        index,
        [
            ("PLATS PRINCIPAUX", []),
            ("PÂTES", ["POULET RÔTI"]),
            ("DESSERTS", []),
            ("BISCUIT", ["MOUSSE"]),
            ("BONUS", ["CRÊPES"]),
        ],
    )

    sections = read_index(index)
    assert [(section.chapter, section.name) for section in sections] == [
        ("PLATS PRINCIPAUX", "PÂTES"),
        ("DESSERTS", "BISCUIT"),
        ("DESSERTS", "BONUS"),
    ]

    # A chapter heading immediately followed by another chapter heading
    # does not leave a stale chapter on the sections after the second one.
    write_index_docx(
        index,
        [("VIEUX", []), ("NOUVEAU", []), ("PÂTES", ["POULET RÔTI"])],
    )
    assert [(s.chapter, s.name) for s in read_index(index)] == [("NOUVEAU", "PÂTES")]


def test_build_book_tree_applies_chapter_override(tmp_path: Path) -> None:
    recettes = tmp_path / "Recettes"
    recettes.mkdir(parents=True)
    _write_docx(recettes / "Mousse.docx", "Mousse", [], [])
    index = tmp_path / "INDEX.docx"
    write_index_docx(index, [("DOUCEURS", []), ("BONUS", ["MOUSSE"])])

    config = Config(source=SourceConfig(root=recettes))
    inferred = _build_book_tree(recettes, read_index(index), config)
    # The most recent entry-free heading is the chapter.
    assert inferred.sections[0].chapter_name == "DOUCEURS"

    overridden = Config(source=SourceConfig(root=recettes), section_chapters={"bonus": ""})
    tree = _build_book_tree(recettes, read_index(index), overridden)
    assert tree.sections[0].chapter_name == ""


def test_read_index_flow_resolves_inherited_fonts(tmp_path: Path) -> None:
    """An unstyled run's font is resolved, never left None.

    The pptx TOC render re-emits IndexRun.font verbatim, so a None there
    falls to the deck's theme font instead of what Word paints the source
    document in: the default-template walk (docDefaults → theme) must fill
    every visible run's name (the default template's minor theme font).
    """
    _, index = _make_corpus_and_index(tmp_path)
    lines, _ = read_index_flow(index)
    for line in lines:
        for run in line.runs:
            if run.text.strip():
                assert run.font == "Cambria"


def test_read_index_flow_explicit_font_wins(tmp_path: Path) -> None:
    """A run's own w:rFonts name beats the style chain and docDefaults."""
    doc = Document()
    paragraph = doc.add_paragraph("       1. POULET RÔTI")
    for run in paragraph.runs:
        run.font.bold = True
        run.font.size = DocxPt(12)
        run.font.name = "Georgia"
    doc.save(str(index := tmp_path / "INDEX.docx"))

    lines, _ = read_index_flow(index)
    entry = next(line for line in lines if line.kind == "entry")
    assert [run.font for run in entry.runs if run.text.strip()] == ["Georgia"]


def test_read_index_flow_classifies_and_tags_lines(tmp_path: Path) -> None:
    _, index = _make_corpus_and_index(tmp_path)
    lines, sections = read_index_flow(index)

    # The section list is exactly what read_index sees (same classification).
    assert sections == read_index(index)

    # First line is the 32pt document title; 16pt headings become sections;
    # 12pt bold lines are entries; the rest are blanks.
    assert lines[0].kind == "title"
    kinds = [line.kind for line in lines]
    assert "section" in kinds and "entry" in kinds and "blank" in kinds
    section_texts = [line.text.strip() for line in lines if line.kind == "section"]
    # Entry-free headings (EMPTY) still render — they are just not sections.
    assert section_texts == ["PLATS", "DOUCEURS", "EMPTY"]

    # Entries carry their position in the parsed section list.
    entries = [line for line in lines if line.kind == "entry"]
    assert [(line.section_idx, line.entry_idx) for line in entries] == [
        (0, 0),
        (0, 1),
        (1, 0),
        (1, 1),
        (1, 2),
    ]
    # Manual-space indentation survives in the raw text.
    assert entries[0].text == "       1. POULET RÔTI"


def test_build_book_tree_matches_files_and_skips_unknown(tmp_path: Path) -> None:
    recettes, index = _make_corpus_and_index(tmp_path)
    tree = _build_book_tree(recettes, read_index(index), Config(source=SourceConfig(root=recettes)))
    assert [s.name for s in tree.sections] == ["PLATS", "DOUCEURS"]
    assert [r.source_path.stem for r in tree.sections[0].recipes] == ["Poulet roti", "Boeuf"]
    # TARTE matched; GATEAU FANTOME has no file and is skipped.
    assert [r.source_path.stem for r in tree.sections[1].recipes] == ["Mousse", "Tarte"]
    # Files not in the index ("Orphan") never appear in the tree.
    assert all(r.source_path.stem != "Orphan" for s in tree.sections for r in s.recipes)
    # entry_stubs aligns with the index entries, None where unmatched.
    first = tree.sections[1].entry_stubs
    assert [stub.recipe_id if stub else None for stub in first] == [
        "Mousse",
        "Tarte",
        None,
    ]


def test_read_index_flow_carries_explicit_breaks(tmp_path: Path) -> None:
    """Word-inserted breaks land on the flow lines: a run ``<w:br
    type="page"/>`` before a section heading (cursor on the heading,
    Ctrl+Enter) marks it break-before; the "Page break before" paragraph
    property marks it too; a break after a line's text marks break-after."""
    recettes, _ = _make_corpus_and_index(tmp_path)
    del recettes
    index = tmp_path / "INDEX BREAKS.docx"
    circulated = Document()
    circulated.add_paragraph("       INDEX DES RECETTES")
    title_run = circulated.paragraphs[0].runs[0]
    title_run.font.size = DocxPt(32)
    # Heading preceded by its own empty break-paragraph (Ctrl+Enter layout):
    br_p = circulated.add_paragraph()
    br_run = br_p.add_run()
    br = br_run._r.makeelement(qn("w:br"), {qn("w:type"): "page"})
    br_run._r.append(br)
    plats = circulated.add_paragraph("       PLATS")
    plats.runs[0].font.size = DocxPt(16)
    entry = circulated.add_paragraph("       1. POULET RÔTI")
    entry.runs[0].font.bold = True
    entry.runs[0].font.size = DocxPt(12)
    # Entry ended with a manual break run:
    entry2 = circulated.add_paragraph("       2. BOEUF")
    entry2.runs[0].font.bold = True
    entry2.runs[0].font.size = DocxPt(12)
    br_run2 = entry2.add_run()
    br2 = br_run2._r.makeelement(qn("w:br"), {qn("w:type"): "page"})
    br_run2._r.append(br2)
    # Section carrying the "Page break before" paragraph property:
    douceurs = circulated.add_paragraph("       DOUCEURS")
    douceurs.runs[0].font.size = DocxPt(16)
    douceurs._p.get_or_add_pPr().append(circulated.element.makeelement(qn("w:pageBreakBefore"), {}))
    circulated.save(str(index))

    lines, _ = read_index_flow(index)
    kinds = [(ln.text.strip(), ln.page_break_before, ln.page_break_after) for ln in lines]
    # Blank break-paragraph: break before — its (empty) line lands on the
    # top of the new page, matching Word's layout of the break run.
    (title, blank_break, *rest) = kinds
    assert title == ("INDEX DES RECETTES", False, False)
    assert blank_break == ("", True, False)
    assert rest == [
        ("PLATS", False, False),
        ("1. POULET RÔTI", False, False),
        ("2. BOEUF", False, True),
        ("DOUCEURS", True, False),
    ]


def test_walk_index_falls_back_to_folder_when_index_missing(tmp_path: Path) -> None:
    recettes, _ = _make_corpus_and_index(tmp_path)
    config = Config(source=SourceConfig(root=recettes))
    tree = walk_index(recettes, tmp_path / "missing.docx", config)
    # The folder walk found the two folders, in NFC-sorted order.
    assert [s.name for s in tree.sections] == ["Desserts", "Plats"]
    assert sum(len(s.recipes) for s in tree.sections) == 5


def test_fuzzy_alias_scorer() -> None:
    assert pair_score("3. POTAGE COURGE BUTTERNUT", "Potage à la courge butternut") >= 0.8
    assert pair_score("4. SOUPE TOMATE ET RIZ", "Soupe tomates et riz") >= 0.8
    assert pair_score("10. SPARE-RIB CHINOIS", "Spare-ribs chinois") >= 0.8
    assert pair_score("8. ROULEAU AUX CHOUX DE FLORENCE", "Rouleau au chou") >= 0.66


def test_normalize_entry_runs_strips_indent_and_numbering() -> None:
    # "       2.ENTRÉE" (no space after the dot): indent and number both go;
    # positioning is the paragraph's indent, so no spaces are re-inserted.
    no_gap = IndexRun("       2.ENTRÉE AUX ARTICHAUTS", 12.0, True, None, "FF00FF", "Georgia")
    stripped = _normalize_entry_runs((no_gap,))
    assert stripped[0].text == "ENTRÉE AUX ARTICHAUTS"
    assert stripped[0].font == "Georgia" and stripped[0].color == "FF00FF"

    # Multi-run lines: whitespace + number span removed across runs.
    indent = IndexRun("       ", 12.0, True, None, None, "Georgia")
    number = IndexRun("3. ", 12.0, True, None, "0000FF", "Georgia")
    rest = IndexRun("FONDUE PARMESAN", 12.0, True, None, None, "Georgia")
    multi = _normalize_entry_runs((indent, number, rest))
    assert [(spec.text, spec.color) for spec in multi] == [
        ("FONDUE PARMESAN", None),
    ]

    # Unnumbered hand-spaced rows lose their leading whitespace too.
    plain = IndexRun("       CRÊPES À L'ANCIENNE", 12.0, True, None, None, "Georgia")
    assert _normalize_entry_runs((plain,))[0].text == "CRÊPES À L'ANCIENNE"

    # Flush-left unnumbered rows pass through untouched.
    flush = IndexRun("GALETTES DE SARRASIN", 12.0, True, None, "FF0000", "Georgia")
    assert _normalize_entry_runs((flush,))[0].text == "GALETTES DE SARRASIN"
    assert _normalize_entry_runs((flush,))[0].color == "FF0000"


def test_bulletize_entry_runs_recurs_color_keeps_font() -> None:
    # A colored entry (already normalized) becomes bullet(+tab)-in-source-
    # colour + black text, bullet inheriting the first content run's
    # font/weight; the tab snaps the text to the entry margin.
    source = IndexRun("POULET RÔTI", 12.0, True, None, "38761D", "Georgia")
    out = _bulletize_entry_runs((source,))
    assert [(spec.text, spec.color) for spec in out] == [
        (_ENTRY_BULLET + "\t", "38761D"),
        ("POULET RÔTI", _ENTRY_BLACK),
    ]
    assert out[0].font == "Georgia" and out[0].bold is True

    # No explicit colour in the source: the bullet stays uncoloured (black).
    plain = _bulletize_entry_runs((IndexRun("MOUSSE", 12.0, True, None, None, "Georgia"),))
    assert [(spec.text, spec.color) for spec in plain] == [
        (_ENTRY_BULLET + "\t", None),
        ("MOUSSE", _ENTRY_BLACK),
    ]

    # A colour appearing on a later run is still picked up.
    spread = _bulletize_entry_runs(
        (
            IndexRun("", 12.0, True, None, None, "Georgia"),
            IndexRun("MIJOTEUSE", 12.0, True, None, "833C00", "Georgia"),
        )
    )
    assert [(spec.text, spec.color) for spec in spread] == [
        (_ENTRY_BULLET + "\t", "833C00"),
        ("MIJOTEUSE", _ENTRY_BLACK),
    ]


def test_uniform_section_indent_strips_all_headings() -> None:
    # Two headings hand-spaced differently (6 and 38 spaces) both lose their
    # leading whitespace; title text and styling are preserved.
    few = IndexRun("      BONUS", 16.0, None, None, None, None)
    many = IndexRun("                                    DESSERTS", 16.0, None, None, None, None)
    out = _uniform_section_indent((few,)) + _uniform_section_indent((many,))
    texts = [spec.text for spec in out]
    assert texts == ["BONUS", "DESSERTS"]

    # Multi-run headings: whitespace runs drop, title runs survive.
    spaces = IndexRun("        ", 16.0, None, None, None, None)
    title = IndexRun("PLAT PRINCIPAL BOEUF", 16.0, None, None, None, None)
    assert [spec.text for spec in _uniform_section_indent((spaces, title))] == [
        "PLAT PRINCIPAL BOEUF"
    ]


def test_read_index_flow_remaps_colors(tmp_path: Path) -> None:
    """IndexRun colors go through the build's color remap table."""
    doc = Document()
    paragraph = doc.add_paragraph("       1. POULET RÔTI")
    for run in paragraph.runs:
        run.font.size = DocxPt(12)
        run.font.bold = True
        run.font.color.rgb = DocxRGB(0xF7, 0x5D, 0x5D)
    doc.save(str(index := tmp_path / "INDEX.docx"))

    lines, _ = read_index_flow(index, {"#f75d5d": "#f75d4d"})
    entry = next(line for line in lines if line.kind == "entry")
    assert [run.color for run in entry.runs if run.text.strip()] == ["f75d4d"]

    # Without a table the source color stands.
    lines, _ = read_index_flow(index)
    entry = next(line for line in lines if line.kind == "entry")
    assert [run.color for run in entry.runs if run.text.strip()] == ["F75D5D"]


def test_override_line_fonts_renames_chrome_runs_and_mark(tmp_path: Path) -> None:
    """``[toc]`` font overrides hit title/section lines (runs + mark font);
    entries and blanks keep their source fonts."""
    _, index = _make_corpus_and_index(tmp_path)
    lines, _ = read_index_flow(index)
    overridden = override_line_fonts(lines, title_font="Bodoni 72", section_font="Helvetica Neue")

    for original, new in zip(lines, overridden):
        if original.kind in ("title", "section"):
            visible = [run for run in new.runs if run.text.strip()]
            expected = "Bodoni 72" if original.kind == "title" else "Helvetica Neue"
            assert visible, f"{original.kind} line carries a visible run"
            assert all(run.font == expected for run in visible)
            assert new.mark_font == expected
        else:
            assert new.runs == original.runs
            assert new.mark_font == original.mark_font


def test_override_line_fonts_partial_and_noop() -> None:
    """A None argument leaves that kind's fonts untouched; a fully None call
    returns the input lines unchanged."""
    section = IndexFlowLine(
        "section",
        "PLATS",
        (IndexRun("PLATS", 16.0, True, None, None, "Georgia"),),
        12.0,
        mark_font="Georgia",
    )
    entry = IndexFlowLine(
        "entry",
        "       1. POULET RÔTI",
        (IndexRun("POULET RÔTI", 12.0, True, None, None, "Georgia"),),
        12.0,
        mark_font="Georgia",
    )
    lines = [section, entry]

    # Section-only override: the entry keeps Georgia.
    out = override_line_fonts(lines, section_font="Arial")
    assert out[0].runs[0].font == "Arial" and out[0].mark_font == "Arial"
    assert out[1] is entry

    # Title-only override: the section keeps Georgia.
    out = override_line_fonts(lines, title_font="Bodoni 72")
    assert out[0] is section

    # No overrides: identity.
    assert override_line_fonts(lines) is lines


def test_override_line_fonts_doc_title_wins_over_title() -> None:
    """``doc_title_font`` targets the document-title line(s) and takes
    precedence over ``title_font`` when both are set."""
    title = IndexFlowLine(
        "title",
        "       INDEX DES RECETTES",
        (IndexRun("       INDEX DES RECETTES", 32.0, None, None, None, "Playfair Display"),),
        12.0,
        mark_font="Arial",
    )
    lines = [title]

    # doc_title_font alone.
    out = override_line_fonts(lines, title_font="Arial", doc_title_font="Bodoni 72")
    assert out[0].runs[0].font == "Bodoni 72"
    assert out[0].mark_font == "Bodoni 72"

    # Falls back to title_font when doc_title_font is None.
    out = override_line_fonts(lines, title_font="Arial")
    assert out[0].runs[0].font == "Arial"

    # doc_title_font alone, no title_font.
    out = override_line_fonts(lines, doc_title_font="Bodoni 72")
    assert out[0].runs[0].font == "Bodoni 72"
