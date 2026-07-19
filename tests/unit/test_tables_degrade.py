"""Tests for table degradation to text."""

from pathlib import Path

from docbuilder.ingest.book_tree import RecipeStub
from docbuilder.ir.parser import parse_recipe


def test_table_cells_become_body_blocks(fixtures_dir: Path, caplog) -> None:
    stub = RecipeStub(
        recipe_id="table_recipe",
        source_path=fixtures_dir / "table_recipe.docx",
        section_name="",
        is_legacy=False,
    )
    with caplog.at_level("INFO"):
        recipe = parse_recipe(stub, fixtures_dir / "tmp_images_table")

    texts = [b.text for b in recipe.blocks]
    assert "Légume" in texts
    assert "Quantité" in texts
    assert "Carotte" in texts
    assert "200g" in texts

    info_messages = [r.message for r in caplog.records if r.levelname == "INFO"]
    assert len(info_messages) == 1
    assert "table degraded to text" in info_messages[0]
