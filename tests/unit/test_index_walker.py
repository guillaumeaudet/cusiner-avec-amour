"""Unit tests for the INDEX-driven BookTree builder."""

from pathlib import Path

from docbuilder.config import Config, SourceConfig
from docbuilder.ingest.index_walker import (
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
    _ENTRY_INDENT_SPACES,
    _SECTION_INDENT_SPACES,
    _bulletize_entry_runs,
    _normalize_entry_runs,
    _uniform_section_indent,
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
    names = [name for name, _ in sections]
    # Entry-free headings (EMPTY) are chapters and produce no section.
    assert names == ["PLATS", "DOUCEURS"]
    # Numbering prefixes are stripped; entries stay in index order.
    assert sections[0][1] == ["POULET RÔTI", "BOEUF"]
    assert sections[1][1] == ["MOUSSE", "TARTE", "GATEAU FANTOME"]


def test_read_index_ignores_document_title(tmp_path: Path) -> None:
    _, index = _make_corpus_and_index(tmp_path)
    all_titles = [t for _, entries in read_index(index) for t in entries]
    assert not any("INDEX DES RECETTES" in t for t in all_titles)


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
    tree = _build_book_tree(recettes, read_index(index))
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


def test_normalize_entry_runs_levels_and_strips() -> None:
    n = _ENTRY_INDENT_SPACES
    # "       2.ENTRÉE" (no space after the dot): indent and number both go;
    # one uniform deeper level is placed; styling survives.
    no_gap = IndexRun("       2.ENTRÉE AUX ARTICHAUTS", 12.0, True, None, "FF00FF", "Georgia")
    stripped = _normalize_entry_runs((no_gap,))
    assert stripped[0].text == " " * n + "ENTRÉE AUX ARTICHAUTS"
    assert stripped[0].font == "Georgia" and stripped[0].color == "FF00FF"

    # Multi-run lines: whitespace + number span removed across runs, one
    # uniform indent placed on the first kept character.
    indent = IndexRun("       ", 12.0, True, None, None, "Georgia")
    number = IndexRun("3. ", 12.0, True, None, "0000FF", "Georgia")
    rest = IndexRun("FONDUE PARMESAN", 12.0, True, None, None, "Georgia")
    multi = _normalize_entry_runs((indent, number, rest))
    assert [(spec.text, spec.color) for spec in multi] == [
        (" " * n + "FONDUE PARMESAN", None),
    ]

    # Unnumbered hand-spaced rows also collapse to the uniform level.
    plain = IndexRun("       CRÊPES À L'ANCIENNE", 12.0, True, None, None, "Georgia")
    assert _normalize_entry_runs((plain,))[0].text == " " * n + "CRÊPES À L'ANCIENNE"

    # Flush-left unnumbered rows get the same level.
    flush = IndexRun("GALETTES DE SARRASIN", 12.0, True, None, "FF0000", "Georgia")
    assert _normalize_entry_runs((flush,))[0].text == " " * n + "GALETTES DE SARRASIN"
    assert _normalize_entry_runs((flush,))[0].color == "FF0000"


def test_bulletize_entry_runs_recurs_color_keeps_font() -> None:
    n = _ENTRY_INDENT_SPACES
    # A colored entry (already normalized) becomes bullet-in-source-colour +
    # black text, bullet inheriting the first content run's font/weight.
    source = IndexRun(" " * n + "POULET RÔTI", 12.0, True, None, "38761D", "Georgia")
    out = _bulletize_entry_runs((source,))
    assert [(spec.text, spec.color) for spec in out] == [
        (" " * n + _ENTRY_BULLET, "38761D"),
        ("POULET RÔTI", _ENTRY_BLACK),
    ]
    assert out[0].font == "Georgia" and out[0].bold is True

    # No explicit colour in the source: the bullet stays uncoloured (black).
    plain = _bulletize_entry_runs(
        (IndexRun(" " * n + "MOUSSE", 12.0, True, None, None, "Georgia"),)
    )
    assert [(spec.text, spec.color) for spec in plain] == [
        (" " * n + _ENTRY_BULLET, None),
        ("MOUSSE", _ENTRY_BLACK),
    ]

    # A colour appearing on a later run is still picked up.
    spread = _bulletize_entry_runs(
        (
            IndexRun(" " * n, 12.0, True, None, None, "Georgia"),
            IndexRun("MIJOTEUSE", 12.0, True, None, "833C00", "Georgia"),
        )
    )
    assert [(spec.text, spec.color) for spec in spread] == [
        (" " * _ENTRY_INDENT_SPACES + _ENTRY_BULLET, "833C00"),
        ("MIJOTEUSE", _ENTRY_BLACK),
    ]


def test_uniform_section_indent_levels_all_headings() -> None:
    # Two headings hand-spaced differently (6 and 38 spaces) collapse to the
    # same 12-space level; styling after the whitespace is preserved.
    few = IndexRun("      BONUS", 16.0, None, None, None, None)
    many = IndexRun("                                    DESSERTS", 16.0, None, None, None, None)
    out = _uniform_section_indent((few,)) + _uniform_section_indent((many,))
    texts = [spec.text for spec in out]
    indents = [len(text) - len(text.lstrip(" ")) for text in texts]
    # Both carry the identical 12-space indent, title text intact.
    assert indents == [_SECTION_INDENT_SPACES, _SECTION_INDENT_SPACES]
    assert texts[0].strip() == "BONUS" and texts[1].strip() == "DESSERTS"

    # Multi-run headings: whitespace runs collapse into one uniform indent.
    spaces = IndexRun("        ", 16.0, None, None, None, None)
    title = IndexRun("PLAT PRINCIPAL BOEUF", 16.0, None, None, None, None)
    assert _uniform_section_indent((spaces, title))[0].text.startswith(" " * _SECTION_INDENT_SPACES)
