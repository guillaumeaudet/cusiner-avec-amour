"""Integration test: index-driven build output."""

from pathlib import Path

from pptx import Presentation
from typer.testing import CliRunner

from docbuilder.cli import app
from docbuilder.render.toc_index import _ENTRY_BULLET, _ENTRY_INDENT_SPACES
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
    # 1 opening blank + 1 TOC page (the index doc look) + (2 dividers +
    # blank verso each) + 4 recipes = 10 slides.
    assert len(prs.slides) == 10
    assert firsts[0] == ""
    assert firsts[1] == "INDEX DES RECETTES"
    assert firsts[2:] == [
        "DOUCEURS",
        "",  # blank verso after the divider
        "Mousse",
        "Tarte",
        "PLATS",
        "",
        "Boeuf",
        "Poulet rôti",
    ]
    # Entry rows are levelled to _ENTRY_INDENT_SPACES deeper than the section
    # level, drop the source's "N." numbering, and carry a bullet prefix;
    # sections stay unnumbered, like the source document; blanks count but
    # stay unnumbered. ("•" is bullet text: source colour becomes the
    # bullet's colour and the item text goes black — coloured verified in
    # test_index_toc.py.)
    entry_indent = " " * _ENTRY_INDENT_SPACES
    bullet = _ENTRY_BULLET
    toc_lines = [
        ("".join(r.text for r in p.runs[:-1]), p.runs[-1].text)
        for p in prs.slides[1].shapes[0].text_frame.paragraphs
        if p.runs and "\t" in p.runs[-1].text
    ]
    assert toc_lines == [
        (entry_indent + bullet + "MOUSSE", "\t5"),
        (entry_indent + bullet + "TARTE", "\t6"),
        (entry_indent + bullet + "BOEUF", "\t9"),
        (entry_indent + bullet + "POULET RÔTI", "\t10"),
    ]


def test_build_with_index_skips_unlisted_recipes(tmp_path: Path) -> None:
    _named_corpus(tmp_path)
    index = tmp_path / "INDEX RECETTES.docx"
    write_index_docx(index, [("PLATS", ["BOEUF"])])
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    assert len(prs.slides) == 5  # blank + TOC + divider + blank verso + recipe
    assert _first_text_per_slide(prs) == [
        "",
        "INDEX DES RECETTES",
        "PLATS",
        "",
        "Boeuf",
    ]


def test_build_without_index_uses_folder_walk(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output
    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    # 1 opening blank + 1 TOC + 2 × (divider + blank verso + 2 recipes) —
    # folder behaviour unchanged apart from the blank versos.
    assert len(prs.slides) == 10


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


def test_toc_paginates_and_keeps_source_flow(tmp_path: Path) -> None:
    titles = _big_index_corpus(tmp_path)
    index = tmp_path / "INDEX RECETTES.docx"
    write_index_docx(index, [(name, entries) for name, entries in titles.items()])
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    # 2 TOC pages + a padding blank (keeping the FIRST divider on a
    # right-hand page) + 2 × (divider + blank verso + 40 recipes) = 88
    # slides (book-opening blank included).
    assert len(prs.slides) == 88

    # TOC pages lead the deck (after the opening blank); collect every
    # numbered entry line.
    numbers: dict[str, int] = {}
    toc_slide_count = 0
    for slide in prs.slides:
        if not slide.shapes:  # the book-opening blank is not a TOC page
            continue
        tf = slide.shapes[0].text_frame
        first = tf.text.strip().splitlines()[0] if tf.text.strip() else ""
        if first == "PLATS":  # first divider marks the end of the TOC pages
            break
        toc_slide_count += 1
        for p in tf.paragraphs:
            runs = p.runs
            if len(runs) < 2 or "\t" not in runs[-1].text:
                continue
            key = "".join(r.text for r in runs[:-1]).strip()
            assert key not in numbers, f"{key} on two TOC pages"
            numbers[key] = int(runs[-1].text.split("\t")[1])
    assert toc_slide_count == 2
    assert len(numbers) == 80  # 40 BOEUF + 40 MOUSSE, each exactly once

    # Page numbers resolve to real slides (blank page 1, TOC pages 2-3,
    # padded blank page 4, PLATS divider = page 5, its blank verso is
    # unnumbered page 6, BOEUF K00..39 = pages 7..46, DESSERTS divider =
    # page 47 — 46 slides so far, so no pad is needed and the divider
    # stays on a right page — its blank verso is unnumbered page 48,
    # MOUSSE K00..39 = pages 49..88).
    # Row labels are the bare names behind a "• " bullet — source numbering
    # is dropped.
    bullet = _ENTRY_BULLET
    assert numbers[bullet + "BOEUF K00"] == 7
    assert numbers[bullet + "BOEUF K39"] == 46
    assert numbers[bullet + "MOUSSE K00"] == 49
    assert numbers[bullet + "MOUSSE K39"] == 88

    # Content follows the TOC pages in index order; each divider is followed
    # by its blank verso.
    firsts = _first_text_per_slide(prs)
    assert firsts[4:7] == [
        "PLATS",
        "",  # blank verso
        "BOEUF K00",
    ]
