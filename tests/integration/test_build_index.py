"""Integration test: index-driven build output."""

from pathlib import Path

from pptx import Presentation
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import _write_docx, make_config_file, make_corpus, write_index_docx


def _index_config(tmp_path: Path, index: Path) -> Path:
    """docbuilder.toml pointing the source at an index docx."""
    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{tmp_path / "Recettes"}"
index = "{index}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "image-top"
""",
        encoding="utf-8",
    )
    return config


def _named_corpus(tmp_path: Path) -> None:
    recettes = tmp_path / "Recettes"
    plats = recettes / "Plats"
    desserts = recettes / "Desserts"
    plats.mkdir(parents=True)
    desserts.mkdir(parents=True)
    _write_docx(plats / "Poulet roti.docx", "Poulet rôti", ["Sel"], ["Cuire"])
    _write_docx(plats / "Boeuf.docx", "Boeuf", [], ["Griller"])
    _write_docx(desserts / "Mousse.docx", "Mousse", ["Chocolat"], ["Battre"])
    _write_docx(desserts / "Tarte.docx", "Tarte", ["Pommes"], ["Cuire"])


def _first_text_per_slide(prs) -> list[str]:
    lines: list[str] = []
    for slide in prs.slides:
        first = ""
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                first = shape.text_frame.text.strip().splitlines()[0]
                break
        lines.append(first)
    return lines


def test_build_with_index_drives_order_and_sections(tmp_path: Path) -> None:
    _named_corpus(tmp_path)
    index = tmp_path / "INDEX RECETTES.docx"
    # Index order: desserts first, plats reversed.
    write_index_docx(
        index,
        [
            ("DOUCEURS", ["MOUSSE", "TARTE"]),
            ("PLATS", ["BOEUF", "POULET RÔTI"]),
        ],
    )
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    firsts = _first_text_per_slide(prs)
    # 1 TOC + (2 dividers + blank verso each) + 4 recipes = 9 slides.
    assert len(prs.slides) == 9
    assert firsts[1:] == [
        "DOUCEURS",
        "",  # blank verso after the divider
        "Mousse",
        "Tarte",
        "PLATS",
        "",
        "Boeuf",
        "Poulet rôti",
    ]
    # TOC lines carry index-driven page numbers (blanks count, unnumbered).
    toc_lines = [
        (p.runs[0].text, p.runs[-1].text)
        for p in prs.slides[0].shapes[0].text_frame.paragraphs
        if p.runs and "\t" in p.runs[-1].text
    ]
    assert toc_lines == [
        ("DOUCEURS", "\t2"),
        ("Mousse", "\t4"),
        ("Tarte", "\t5"),
        ("PLATS", "\t6"),
        ("Boeuf", "\t8"),
        ("Poulet rôti", "\t9"),
    ]


def test_build_with_index_skips_unlisted_recipes(tmp_path: Path) -> None:
    _named_corpus(tmp_path)
    index = tmp_path / "INDEX RECETTES.docx"
    write_index_docx(index, [("PLATS", ["BOEUF"])])
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    assert len(prs.slides) == 4  # TOC + divider + blank verso + one recipe
    assert _first_text_per_slide(prs) == ["Table des matières", "PLATS", "", "Boeuf"]


def test_build_without_index_uses_folder_walk(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output
    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    # 1 TOC + 2 × (divider + blank verso + 2 recipes) — folder behaviour
    # unchanged apart from the blank versos.
    assert len(prs.slides) == 9


def _big_index_corpus(tmp_path: Path, per_section: int = 40) -> dict[str, list[str]]:
    """Corpus large enough to force the TOC onto multiple pages.

    Recipes get a unique letter token ("K00") because the matcher drops
    standalone digits: "BOEUF 39" and "BOEUF 2" would share the same token
    set and tie at score 1.0, letting the greedy scramble the pairing.
    """
    recettes = tmp_path / "Recettes"
    plats = recettes / "Plats"
    desserts = recettes / "Desserts"
    plats.mkdir(parents=True)
    desserts.mkdir(parents=True)
    titles = {}
    for i in range(per_section):
        _write_docx(plats / f"Boeuf K{i:02d}.docx", f"BOEUF K{i:02d}", [], ["Griller"])
        _write_docx(desserts / f"Mousse K{i:02d}.docx", f"MOUSSE K{i:02d}", [], ["Battre"])
    titles["PLATS"] = [f"BOEUF K{i:02d}" for i in range(per_section)]
    titles["DESSERTS"] = [f"MOUSSE K{i:02d}" for i in range(per_section)]
    return titles


def test_toc_paginates_and_keeps_sections_whole(tmp_path: Path) -> None:
    titles = _big_index_corpus(tmp_path)
    index = tmp_path / "INDEX RECETTES.docx"
    write_index_docx(index, [(name, entries) for name, entries in titles.items()])
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    # 2 TOC pages + 2 × (divider + blank verso + 40 recipes) = 86 slides.
    assert len(prs.slides) == 86

    # TOC pages lead the deck; map TOC line text -> page index.
    toc_pages: dict[int, dict[str, str]] = {}
    toc_count = 0
    for idx, slide in enumerate(prs.slides):
        tf = slide.shapes[0].text_frame
        first = tf.text.strip().splitlines()[0] if tf.text.strip() else ""
        if not first.startswith("Table des matières"):
            break
        toc_count += 1
        toc_pages[toc_count - 1] = {}
        for p in tf.paragraphs:
            runs = p.runs
            if len(runs) < 2 or "\t" not in runs[-1].text:
                continue
            toc_pages[toc_count - 1][runs[0].text.strip()] = runs[-1].text
    assert toc_count == 2
    assert all("Table des matières" in text for text in
               [prs.slides[i].shapes[0].text_frame.text for i in range(toc_count)])

    # Every recipe line exists exactly once, and each section block (header +
    # all its recipes) sits entirely on one TOC page.
    seen: dict[str, int] = {}
    for page_idx, lines in toc_pages.items():
        for text in lines:
            assert text not in seen, f"{text} on two TOC pages"
            seen[text] = page_idx
    for name, entries in titles.items():
        pages_of_block = {seen[name]} | {seen[e] for e in entries}
        assert len(pages_of_block) == 1, f"{name} split across TOC pages {pages_of_block}"

    # Page numbers still resolve to real slides: PLATS divider = page 3 (after
    # the two TOC pages), its blank verso is unnumbered page 4, BOEUF K00..39
    # = pages 5..44, DESSERTS divider = page 45.
    assert toc_pages[0]["PLATS"] == "\t3"
    assert toc_pages[0]["BOEUF K00"] == "\t5"
    assert toc_pages[0]["BOEUF K39"] == "\t44"
    assert toc_pages[1]["DESSERTS"] == "\t45"
    assert toc_pages[1]["MOUSSE K00"] == "\t47"

    # Content follows the TOC pages in index order; each divider is followed
    # by its blank verso.
    firsts = _first_text_per_slide(prs)
    assert firsts[:5] == [
        "Table des matières",
        "Table des matières (suite)",
        "PLATS",
        "",  # blank verso
        "BOEUF K00",
    ]
