"""Integration test: end-matter pages after the last section, blank versos included."""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from pptx import Presentation
from typer.testing import CliRunner

from docbuilder.cli import app
from tests.integration import make_config_file, make_corpus


def _write_end_doc(path: Path, title: str) -> None:
    doc = Document()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(title)
    run.bold = True
    run.font.size = Pt(28)
    doc.save(str(path))


def _config_with_end_matter(
    tmp_path: Path,
    entries: list[Path],
) -> Path:
    """Write a config whose [source] carries an end_matter list."""
    docs = "\n".join(f'  "{entry}",' for entry in entries)
    config = make_config_file(tmp_path)
    config.write_text(
        f"""
[source]
root = "{tmp_path / "Recettes"}"
end_matter = [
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


def _titles(slides: list) -> list[str]:
    return [s.shapes[0].text_frame.text.strip().splitlines()[0] if s.shapes else "" for s in slides]


def test_end_matter_pages_follow_last_section(tmp_path: Path) -> None:
    recettes = make_corpus(tmp_path)
    remerciements = recettes / "REMERCIEMENTS.docx"
    _write_end_doc(remerciements, "MERCI")
    config = _config_with_end_matter(tmp_path, [remerciements])
    prs = _build(tmp_path, config)
    slides = list(prs.slides)

    # Base deck is 11 slides (opening blank + TOC + parity pad + 2 sections
    # with blank versos + 4 recipes); end matter adds its page + blank
    # verso = 13.
    assert len(slides) == 13
    titles = _titles(slides)
    assert titles[10] == "Tarte"  # last recipe slide before the end matter
    assert titles[11] == "MERCI"
    assert not slides[12].shapes

    # The end-matter page is a normal numbered page: its footer carries its
    # deck position (page = 0-based slide index); the trailing blank stays
    # unnumbered.
    footer_texts = [sh.text_frame.text.strip() for sh in slides[11].shapes if sh.has_text_frame]
    assert "11" in footer_texts


def test_end_matter_missing_file_is_skipped(tmp_path: Path) -> None:
    recettes = make_corpus(tmp_path)
    remerciements = recettes / "REMERCIEMENTS.docx"
    _write_end_doc(remerciements, "MERCI")
    config = _config_with_end_matter(
        tmp_path,
        [recettes / "DoesNotExist.docx", remerciements],
    )
    prs = _build(tmp_path, config)
    slides = list(prs.slides)
    # The missing doc is skipped without failing the build: the standard
    # content deck (11, opening blank included) + MERCI (page 11) + blank
    # verso (page 12).
    assert len(slides) == 13
    assert slides[11].shapes[0].text_frame.text.strip() == "MERCI"
    assert not slides[12].shapes


def test_no_end_matter_key_leaves_deck_unchanged(tmp_path: Path) -> None:
    make_corpus(tmp_path)
    config = make_config_file(tmp_path)
    prs = _build(tmp_path, config)
    slides = list(prs.slides)
    assert len(slides) == 11
    assert _titles(slides)[-1] == "Tarte"
