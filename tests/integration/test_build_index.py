"""Integration test: index-driven build output."""

from pathlib import Path

from pptx import Presentation
from typer.testing import CliRunner

from docbuilder.cli import app
from docbuilder.render.toc_index import _ENTRY_BULLET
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
    # 1 opening blank + 1 TOC page (the index doc look) + 1 parity pad
    # (the first divider must open on an odd page) + (2 dividers + blank
    # verso each) + 4 recipes = 11 slides.
    assert len(prs.slides) == 11
    assert firsts[0] == ""
    assert firsts[1] == "INDEX DES RECETTES"
    assert firsts[2:] == [
        "",  # parity pad so the DOUCEURS divider opens on an odd page
        "DOUCEURS",
        "",  # blank verso after the divider
        "Mousse",
        "Tarte",
        "PLATS",
        "",
        "Boeuf",
        "Poulet rôti",
    ]
    # Entry rows drop the source's "N." numbering and hand-typed indent for
    # the paragraph's real hanging indent; a bullet prefix (source colour
    # becomes the bullet colour) and a tab snapping the text to the entry
    # margin remain; sections stay unnumbered, like the source document;
    # blanks count but stay unnumbered. ("•" is bullet text: source colour
    # becomes the bullet's colour and the item text goes black — coloured
    # verified in test_index_toc.py.)
    bullet = _ENTRY_BULLET
    toc_lines = [
        ("".join(r.text for r in p.runs[:-1]), p.runs[-1].text)
        for p in prs.slides[1].shapes[0].text_frame.paragraphs
        if p.runs and "\t" in p.runs[-1].text
    ]
    assert toc_lines == [
        (bullet + "\tMOUSSE", "\t5"),
        (bullet + "\tTARTE", "\t6"),
        (bullet + "\tBOEUF", "\t9"),
        (bullet + "\tPOULET RÔTI", "\t10"),
    ]


def test_build_with_index_skips_unlisted_recipes(tmp_path: Path) -> None:
    _named_corpus(tmp_path)
    index = tmp_path / "INDEX RECETTES.docx"
    write_index_docx(index, [("PLATS", ["BOEUF"])])
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    # blank + TOC + parity pad + divider + blank verso + recipe
    assert len(prs.slides) == 6
    assert _first_text_per_slide(prs) == [
        "",
        "INDEX DES RECETTES",
        "",  # parity pad so the PLATS divider opens on an odd page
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
    # 1 opening blank + 1 TOC + 1 parity pad + 2 × (divider + blank verso
    # + 2 recipes) — folder behaviour unchanged apart from blank versos.
    assert len(prs.slides) == 11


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


def test_toc_two_column_compacts_to_one_slide(tmp_path: Path) -> None:
    """``[toc] two_column = true``: the same big-index flow packs into two
    compact columns on ONE slide — the two-point entry shrink outweighs the
    section gaps and bottom clearance — and the page numbers account for
    the changed count (the pad before the first divider moves)."""
    titles = _big_index_corpus(tmp_path)
    index = tmp_path / "INDEX RECETTES.docx"
    write_index_docx(index, [(name, entries) for name, entries in titles.items()])
    config = _index_config(tmp_path, index)
    with config.open("a", encoding="utf-8") as fh:
        fh.write("\n[toc]\ntwo_column = true\n")

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    numbers: dict[str, int] = {}
    toc_slide_count = 0
    for slide in prs.slides:
        if not slide.shapes:  # the book-opening blank is not a TOC page
            continue
        first = slide.shapes[0].text_frame.text.strip().splitlines()[0]
        if first == "PLATS":  # first divider marks the end of the TOC pages
            break
        toc_slide_count += 1
        # Two column boxes + the full-width title header box + the slide
        # number callout.
        assert len(slide.shapes) == 4
        assert (
            sum(
                1 for shape in slide.shapes if shape.has_text_frame and "•" in shape.text_frame.text
            )
            >= 1
        )
        # The index title pours full-width above the columns, not inside one.
        assert "INDEX DES RECETTES" in slide.shapes[0].text_frame.text
        for shape in slide.shapes:
            for p in shape.text_frame.paragraphs:
                runs = p.runs
                if len(runs) < 2 or "\t" not in runs[-1].text:
                    continue
                key = "".join(r.text for r in runs[:-1]).strip()
                assert key not in numbers, f"{key} on two TOC columns"
                numbers[key] = int(runs[-1].text.split("\t")[1])
    assert toc_slide_count == 1
    assert len(numbers) == 80  # 40 BOEUF + 40 MOUSSE, each exactly once

    # Page numbers: book-opening blank is page 0, the single TOC slide is
    # page 1; cursor 2 is even, so a parity pad lands page 2 and the PLATS
    # divider opens on odd page 3: BOEUF K00..39 = pages 5..44, DESSERTS
    # divider = 45, MOUSSE K00..39 = 47..86 (two compact columns flow on
    # one slide, one deck page per slide).
    bullet = _ENTRY_BULLET
    assert numbers[bullet + "\tBOEUF K00"] == 5
    assert numbers[bullet + "\tBOEUF K39"] == 44
    assert numbers[bullet + "\tMOUSSE K00"] == 47
    assert numbers[bullet + "\tMOUSSE K39"] == 86
    # Content follows the TOC in index order: opening blank, the two
    # compact columns on one slide, the parity pad, then the first divider.
    firsts = _first_text_per_slide(prs)
    assert firsts[:4] == ["", "INDEX DES RECETTES", "", "PLATS"]


def test_toc_paginates_and_keeps_source_flow(tmp_path: Path) -> None:
    titles = _big_index_corpus(tmp_path)
    index = tmp_path / "INDEX RECETTES.docx"
    write_index_docx(index, [(name, entries) for name, entries in titles.items()])
    config = _index_config(tmp_path, index)

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))
    # 2 TOC pages + no parity pad needed before the FIRST divider (the
    # slides so far already land it on an odd page) + 2 × (divider + blank
    # verso + 40 recipes) = 87 slides (book-opening blank included).
    assert len(prs.slides) == 87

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

    # Page numbers: cover + book-opening blank are unnumbered (the blank
    # is page 0), TOC pages 1-2, PLATS divider = page 3, its blank verso is
    # unnumbered page 4, BOEUF K00..39 = pages 5..44, DESSERTS divider =
    # page 45 (45 slides so far, so no pad is needed and the divider stays
    # on an odd page) — its blank verso is unnumbered page 46, MOUSSE
    # K00..39 = pages 47..86.
    # Row labels are the bare names behind the "•" bullet + snap tab —
    # source numbering is dropped.
    bullet = _ENTRY_BULLET
    assert numbers[bullet + "\tBOEUF K00"] == 5
    assert numbers[bullet + "\tBOEUF K39"] == 44
    assert numbers[bullet + "\tMOUSSE K00"] == 47
    assert numbers[bullet + "\tMOUSSE K39"] == 86

    # Content follows the TOC pages in index order; each divider is followed
    # by its blank verso.
    firsts = _first_text_per_slide(prs)
    assert firsts[3:6] == [
        "PLATS",
        "",  # blank verso
        "BOEUF K00",
    ]
