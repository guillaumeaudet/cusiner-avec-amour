"""Integration test: long recipes split across slides + "(suite)" pages.

A recipe overflowing one page renders multiple PPTX slides (page-1 layout
plus "(suite)" flows), shifts index-mode TOC numbers accordingly, gains
continuation HTML preview pages, and keeps numbered steps continuous.
"""

import re
from pathlib import Path

from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import _write_docx, make_config_file

_LONG_STEPS = 30


def _make_split_corpus(tmp_path: Path) -> None:
    recettes = tmp_path / "Recettes"
    plats = recettes / "Plats principaux"
    plats.mkdir(parents=True)
    _write_docx(
        plats / "cipaille.docx",
        "Cipaille aux bleuets (2 pages)",
        ["Pâte", "Bleuets"],
        [
            f"Étape {i} : abaisser la pâte finement puis la déposer au fond du plat à pâté avec soin."
            for i in range(1, _LONG_STEPS + 1)
        ],
    )
    _write_docx(
        plats / "tarte.docx",
        "Tarte aux pommes",
        ["Pommes"],
        ["Cuire."],
    )


def test_split_recipe_spans_slides_and_pages(tmp_path: Path) -> None:
    _make_split_corpus(tmp_path)
    config = make_config_file(tmp_path)
    # make_config_file defaults to image-top; override to simple, which splits.
    config.write_text(
        f"""
[source]
root = "{tmp_path / "Recettes"}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "simple"
""",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    build = tmp_path / ".build/book"

    # 1 opening blank + 1 TOC + a parity pad then 2 × (divider + blank
    # verso) then the two recipes: the long one takes >= 2 slides.
    from pptx import Presentation

    prs = Presentation(str(build / "book.pptx"))

    def _slide_lines(slide) -> list[str]:
        lines: list[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                lines.extend(s for s in shape.text_frame.text.split("\n") if s.strip())
        return lines

    suite_slides = [
        idx
        for idx, slide in enumerate(prs.slides, start=1)
        if any("(suite)" in line for line in _slide_lines(slide))
    ]
    assert suite_slides, "expected '(suite)' continuation slides"

    # The title marker is stripped everywhere in the book.
    assert "(2 pages)" not in (build / "index.html").read_text(encoding="utf-8")
    for slide in prs.slides:
        assert all("(2 pages)" not in line for line in _slide_lines(slide))

    # Numbered steps continue across pages: every "Étape i" is rendered with
    # prefix i (1..N on page 1), then continues (no restart) on "suite" pages.
    pairs: list[tuple[int, int]] = []
    for slide in prs.slides:
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for line in shape.text_frame.text.split("\n"):
                match = re.match(r"^(\d+)\. (Étape (\d+))", line)
                if match:
                    pairs.append((int(match.group(1)), int(match.group(3))))
    assert pairs, "no numbered steps found"
    assert len(pairs) == _LONG_STEPS
    assert all(seq == num for seq, num in pairs)

    # HTML preview: main page + one page per continuation, all in the section.
    section_dir = build / "pages" / "plats-principaux"
    pages = sorted(p.name for p in section_dir.glob("cipaille*"))
    assert "cipaille.html" in pages
    assert any(name.startswith("cipaille-page") for name in pages)
    continuation = next(section_dir.glob("cipaille-page2.html")).read_text(encoding="utf-8")
    assert "(suite)" in continuation
    assert 'start="' in continuation  # <ol start=N> keeps numbering

    # Folder-mode TOC: the recipe's page number is its FIRST slide
    # (page = 0-based slide index).
    toc_lines = _slide_lines(prs.slides[1])
    cipaille_line = next(line for line in toc_lines if "Cipaille" in line)
    toc_number = int(cipaille_line.rsplit("\t", 1)[1])
    first_recipe_slide = next(
        idx
        for idx, slide in enumerate(prs.slides, start=0)
        if any(line == "Cipaille aux bleuets" for line in _slide_lines(slide))
    )
    assert toc_number == first_recipe_slide


def test_index_mode_numbers_shift_for_multi_slide_recipe(tmp_path: Path) -> None:
    """Index-mode TOC numbers account for a recipe's extra slides."""
    from tests.integration import write_index_docx

    recettes = tmp_path / "Recettes"
    recettes.mkdir()
    _write_docx(
        recettes / "cipaille.docx",
        "Cipaille aux bleuets",
        [],
        [
            f"Étape {i} : abaisser la pâte finement puis la déposer au fond du plat à pâté avec soin."
            for i in range(1, _LONG_STEPS + 1)
        ],
    )
    _write_docx(
        recettes / "mousse.docx",
        "Mousse au chocolat",
        ["Chocolat"],
        ["Battre."],
    )
    index = tmp_path / "INDEX RECETTES.docx"
    write_index_docx(index, [(None, ["CIPAILLE", "MOUSSE"])])

    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{recettes}"
index = "{index}"

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "simple"
""",
        encoding="utf-8",
    )
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output

    from pptx import Presentation

    prs = Presentation(str(tmp_path / ".build/book" / "book.pptx"))

    def _slide_lines(slide) -> list[str]:
        lines: list[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                lines.extend(s for s in shape.text_frame.text.split("\n") if s.strip())
        return lines

    # Index TOC slide: entry lines carry \tN page numbers.
    index_runs: dict[str, int] = {}
    for slide in prs.slides:
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for paragraph in shape.text_frame.paragraphs:
                runs = [r.text for r in paragraph.runs]
                joined = "".join(runs)
                for label in ("CIPAILLE", "MOUSSE"):
                    if label in joined:
                        # The page number is the digits after the tab of the
                        # number run (the bullet run's tab snaps to the text
                        # margin and carries no number).
                        number = next(
                            (
                                t.rsplit("\t", 1)[1]
                                for t in reversed(runs)
                                if "\t" in t and t.rsplit("\t", 1)[1].isdigit()
                            ),
                            None,
                        )
                        if number is not None:
                            index_runs[label] = int(number)

    # Both numbers exist, each equals that recipe's first slide, and the
    # second recipe's number sits after the first recipe's LAST slide.
    assert set(index_runs) == {"CIPAILLE", "MOUSSE"}

    def _first_slide_with(header: str) -> int:
        return next(
            idx
            for idx, slide in enumerate(prs.slides, start=0)
            if any(
                line.startswith(header) and "(suite)" not in line for line in _slide_lines(slide)
            )
        )

    def _last_slide_of_recipe(header: str) -> int:
        suite_slides = [
            idx
            for idx, slide in enumerate(prs.slides, start=0)
            if any(f"{header} (suite)" == line for line in _slide_lines(slide))
        ]
        return max(suite_slides) if suite_slides else _first_slide_with(header)

    assert index_runs["CIPAILLE"] == _first_slide_with("Cipaille aux bleuets")
    mousse_start = index_runs["MOUSSE"]
    assert mousse_start == _first_slide_with("Mousse au chocolat")
    assert mousse_start > _last_slide_of_recipe("Cipaille aux bleuets")
