"""Integration test: front-matter pages before the TOC, blank versos included."""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from pptx import Presentation
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import make_corpus


def _write_front_doc(path: Path, title: str) -> None:
    doc = Document()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(title)
    run.bold = True
    run.font.size = Pt(28)
    doc.save(str(path))


def _front_matter_corpus(tmp_path: Path) -> Path:
    """Build the recipe corpus + two front-matter docs; return the corpus root."""
    recettes = make_corpus(tmp_path)
    _write_front_doc(recettes / "PageTitre.docx", "PAGE TITRE")
    _write_front_doc(recettes / "PRÉFACE.docx", "PRÉFACE")
    return recettes


def _config_with_front_matter(
    tmp_path: Path,
    recettes: Path,
    entries: list[Path],
) -> Path:
    """Write a config whose [source] carries a front_matter list."""
    docs = "\n".join(f'  "{entry}",' for entry in entries)
    config = tmp_path / "docbuilder.toml"
    config.write_text(
        f"""
[source]
root = "{tmp_path / "Recettes"}"
front_matter = [
{docs}
]

[output]
dir = "{tmp_path / ".build/book"}"

[templates]
default = "image-top"
""",
        encoding="utf-8",
    )
    return config


def _build(tmp_path: Path, config: Path) -> Presentation:
    result = CliRunner().invoke(app, ["build", "--config", str(config)])
    assert result.exit_code == 0, result.output
    return Presentation(str(tmp_path / ".build/book" / "book.pptx"))


def test_front_matter_pages_precede_toc(tmp_path: Path) -> None:
    recettes = _front_matter_corpus(tmp_path)
    config = _config_with_front_matter(
        tmp_path,
        recettes,
        [recettes / "PageTitre.docx", recettes / "PRÉFACE.docx"],
    )
    prs = _build(tmp_path, config)
    slides = list(prs.slides)
    titles = [
        s.shapes[0].text_frame.text.strip().splitlines()[0] if s.shapes else "" for s in slides
    ]

    # The cover and opening blank are unnumbered (the blank is page 0);
    # page 1 "PAGE TITRE", page 2 blank, page 3 "PRÉFACE", page 4 blank,
    # page 5 TOC, then a parity pad so the first divider opens on an odd
    # page + 2 sections + blank versos + 4 recipes = 15 slides.
    expected_deck = 6 + 9
    assert len(slides) == expected_deck
    assert titles[:6] == [
        "",
        "PAGE TITRE",
        "",
        "PRÉFACE",
        "",
        "Table des matières",
    ]
    assert titles[6:] == [
        "",  # parity pad so the first divider opens on an odd page
        "Plats principaux",
        "",
        "Poulet rôti",
        "Boeuf",
        "Desserts",
        "",
        "Mousse",
        "Tarte",
    ]


def test_front_matter_shifts_page_numbers(tmp_path: Path) -> None:
    recettes = _front_matter_corpus(tmp_path)
    config = _config_with_front_matter(
        tmp_path,
        recettes,
        [recettes / "PageTitre.docx", recettes / "PRÉFACE.docx"],
    )
    prs = _build(tmp_path, config)
    slides = list(prs.slides)

    # TOC numbers follow the shifted deck: dividers on pages 7 and 11.
    toc = slides[5].shapes[0].text_frame
    numbers = {
        p.runs[0].text: p.runs[-1].text.split("\t")[1]
        for p in toc.paragraphs
        if len(p.runs) > 1 and "\t" in p.runs[-1].text
    }
    assert numbers["Plats principaux"] == "7"
    assert numbers["Poulet rôti"] == "9"
    assert numbers["Boeuf"] == "10"
    assert numbers["Desserts"] == "11"
    assert numbers["Mousse"] == "13"
    assert numbers["Tarte"] == "14"

    # Every non-blank slide's footer matches its deck position (numbering
    # starts at the first content slide; printed page = 0-based index).
    for page, slide in enumerate(slides, start=0):
        if not slide.shapes:
            continue
        texts = [sh.text_frame.text.strip() for sh in slide.shapes if sh.has_text_frame]
        assert str(page) in texts, f"Slide {page} missing its footer number"


def test_front_matter_missing_file_is_skipped(tmp_path: Path) -> None:
    recettes = _front_matter_corpus(tmp_path)
    config = _config_with_front_matter(
        tmp_path,
        recettes,
        [recettes / "DoesNotExist.docx", recettes / "PageTitre.docx"],
    )
    prs = _build(tmp_path, config)
    slides = list(prs.slides)
    # The missing doc is skipped without failing the build: opening blank
    # (page 0) + PAGE TITRE (page 1) + blank verso (page 2) + the standard
    # content deck (9 slides) = 13 slides.
    assert len(slides) == 13
    assert not slides[0].shapes
    assert slides[1].shapes[0].text_frame.text.strip() == "PAGE TITRE"
    assert not slides[2].shapes
