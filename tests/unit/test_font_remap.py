"""Tests for the config-driven run-font remap (ir/font_remap.py)."""

from docbuilder.ir.font_remap import normalize_font_key, remap_block_fonts
from docbuilder.ir.models import Block, TextRun


def _run(text: str, font: str | None = None) -> TextRun:
    return TextRun(text=text, font_name=font)


def _block(runs: list[TextRun], text: str | None = None) -> Block:
    return Block(kind="text", role="body", text=text if text is not None else "", runs=runs)


def test_normalize_font_key_is_case_and_space_tolerant() -> None:
    assert normalize_font_key("  Georgia ") == "georgia"
    assert normalize_font_key("GEORGIA") == normalize_font_key("Georgia")


def test_empty_remap_is_a_noop() -> None:
    blocks = [_block([_run("Bleuets", "Georgia")])]
    assert remap_block_fonts(blocks, {}) == blocks


def test_font_name_is_replaced_keeping_other_fields() -> None:
    blocks = [_block([TextRun(text="Bleuets", font_name="Georgia", bold=True)])]
    out = remap_block_fonts(blocks, {"georgia": "Arial"})
    run = out[0].runs[0]
    assert run.font_name == "Arial"
    assert run.bold is True
    assert run.text == "Bleuets"


def test_unmapped_fonts_pass_through() -> None:
    blocks = [_block([_run("Bleuets", "Calibri"), _run("Farine", "Georgia")])]
    out = remap_block_fonts(blocks, {"Georgia": "Arial"})
    assert [run.font_name for run in out[0].runs] == ["Calibri", "Arial"]


def test_none_font_name_untouched() -> None:
    blocks = [_block([TextRun(text="Bleuets")])]
    out = remap_block_fonts(blocks, {"georgia": "Arial"})
    assert out[0].runs[0].font_name is None


def test_matching_is_case_insensitive() -> None:
    blocks = [_block([_run("Bleuets", "georgia")])]
    out = remap_block_fonts(blocks, {"GEORGIA": "Arial"})
    assert out[0].runs[0].font_name == "Arial"


def test_blocks_without_runs_pass_through() -> None:
    image_block = Block(kind="image", role="body", text="")
    no_run_block = Block(kind="text", role="body", text="plain", runs=[])
    out = remap_block_fonts([image_block, no_run_block], {"georgia": "Arial"})
    assert out[0].text == ""
    assert out[1].text == "plain"


def test_inputs_are_never_mutated() -> None:
    run = _run("Bleuets", "Georgia")
    block = _block([run])
    out = remap_block_fonts([block], {"georgia": "Arial"})
    assert block.runs[0].font_name == "Georgia"
    assert out[0] is not block
    assert out[0].runs[0] is not run
