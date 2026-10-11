"""Unit tests for the INDEX-driven BookTree builder."""

from pathlib import Path

from docbuilder.config import Config, SourceConfig
from docbuilder.ingest.index_walker import _build_book_tree, read_index, walk_index
from docbuilder.ingest.title_match import pair_score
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


def test_build_book_tree_matches_files_and_skips_unknown(tmp_path: Path) -> None:
    recettes, index = _make_corpus_and_index(tmp_path)
    tree = _build_book_tree(recettes, read_index(index))
    assert [s.name for s in tree.sections] == ["PLATS", "DOUCEURS"]
    assert [r.source_path.stem for r in tree.sections[0].recipes] == ["Poulet roti", "Boeuf"]
    # TARTE matched; GATEAU FANTOME has no file and is skipped.
    assert [r.source_path.stem for r in tree.sections[1].recipes] == ["Mousse", "Tarte"]
    # Files not in the index ("Orphan") never appear in the tree.
    assert all(r.source_path.stem != "Orphan" for s in tree.sections for r in s.recipes)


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
