"""Parser tests against golden .docx fixtures."""

from pathlib import Path

import pytest
from docx import Document

from docbuilder.ingest.book_tree import RecipeStub
from docbuilder.ir.parser import parse_recipe


@pytest.fixture
def standard_recipe(fixtures_dir: Path) -> Path:
    return fixtures_dir / "standard_recipe.docx"


@pytest.fixture
def hero_image_recipe(fixtures_dir: Path) -> Path:
    return fixtures_dir / "hero_image_recipe.docx"


def _snapshot_path(fixtures_dir: Path, name: str) -> Path:
    return fixtures_dir.parent / "snapshots" / f"{name}.json"


def _check_or_update_snapshot(request: pytest.FixtureRequest, name: str, actual_json: str) -> None:
    snapshot_path = _snapshot_path(Path(request.getfixturevalue("fixtures_dir")), name)
    snapshot_path.parent.mkdir(parents=True, exist_ok=True)
    if request.config.getoption("--update-snapshots") or not snapshot_path.exists():
        snapshot_path.write_text(actual_json, encoding="utf-8")
    expected = snapshot_path.read_text(encoding="utf-8")
    assert actual_json == expected


def test_parse_standard_recipe(
    fixtures_dir: Path, standard_recipe: Path, request: pytest.FixtureRequest
) -> None:
    stub = RecipeStub(
        recipe_id="standard_recipe",
        source_path=standard_recipe,
        section_name="Plats principaux",
        is_legacy=False,
    )
    recipe = parse_recipe(stub, fixtures_dir / "tmp_images")
    assert recipe.recipe_id == "standard_recipe"
    assert recipe.section_name == "Plats principaux"
    assert recipe.is_legacy is False
    assert recipe.title == "Tarte aux pommes"
    ingredient_lists = [b for b in recipe.blocks_for("ingredients") if b.kind == "list"]
    assert len(ingredient_lists) == 3
    assert all(not b.is_ordered_list for b in ingredient_lists)
    step_lists = [b for b in recipe.blocks_for("steps") if b.kind == "list"]
    assert len(step_lists) == 3
    assert all(b.is_ordered_list for b in step_lists)
    assert len(recipe.images) == 0

    actual_json = recipe.model_dump_json(indent=2)
    _check_or_update_snapshot(request, "standard_recipe", actual_json)


def test_parse_hero_image_recipe(
    fixtures_dir: Path, hero_image_recipe: Path, request: pytest.FixtureRequest
) -> None:
    stub = RecipeStub(
        recipe_id="hero_image_recipe",
        source_path=hero_image_recipe,
        section_name="Soupes",
        is_legacy=False,
    )
    recipe = parse_recipe(stub, fixtures_dir / "tmp_images")
    assert recipe.title == "Soupe à l'oignon"
    assert len(recipe.images) == 1
    image = recipe.images[0]
    assert image.sha256
    assert image.width_emu is not None
    assert image.height_emu is not None
    assert image.local_path.exists()

    actual_json = recipe.model_dump_json(indent=2)
    _check_or_update_snapshot(request, "hero_image_recipe", actual_json)


def test_parse_pure_text_title_fallback(fixtures_dir: Path) -> None:
    stub = RecipeStub(
        recipe_id="pure_text",
        source_path=fixtures_dir / "pure_text.docx",
        section_name="",
        is_legacy=False,
    )
    recipe = parse_recipe(stub, fixtures_dir / "tmp_images")
    assert recipe.title == "This is the first paragraph of plain text."
    assert len(recipe.images) == 0
    assert recipe.blocks[0].role == "title"
    assert all(b.role == "body" for b in recipe.blocks[1:])


def test_parse_french_headings(fixtures_dir: Path) -> None:
    stub = RecipeStub(
        recipe_id="french_headings",
        source_path=fixtures_dir / "french_headings.docx",
        section_name="",
        is_legacy=False,
    )
    recipe = parse_recipe(stub, fixtures_dir / "tmp_images")
    roles = [b.role for b in recipe.blocks]
    assert roles[0] == "title"
    # "Ingrédients" is recognized as a section heading even when styled Titre 1.
    assert roles[1] == "ingredients"


def test_parse_table_degrade(fixtures_dir: Path, caplog) -> None:
    from docbuilder.ir.models import Block

    stub = RecipeStub(
        recipe_id="table_recipe",
        source_path=fixtures_dir / "table_recipe.docx",
        section_name="",
        is_legacy=False,
    )
    with caplog.at_level("INFO"):
        recipe = parse_recipe(stub, fixtures_dir / "tmp_images")
    cells = [
        b
        for b in recipe.blocks
        if b.kind == "text" and b.text in {"Légume", "Quantité", "Carotte", "200g"}
    ]
    assert len(cells) == 4
    assert all(isinstance(b, Block) for b in cells)
    assert any("table degraded to text" in r.message for r in caplog.records)


def test_parse_multi_image_emu_variants(fixtures_dir: Path) -> None:
    stub = RecipeStub(
        recipe_id="multi_image_recipe",
        source_path=fixtures_dir / "multi_image_recipe.docx",
        section_name="",
        is_legacy=False,
    )
    recipe = parse_recipe(stub, fixtures_dir / "tmp_images")
    assert len(recipe.images) >= 3
    emu_values = [(img.width_emu, img.height_emu) for img in recipe.images]
    assert any(w is not None for w, h in emu_values)
    # At least one image should have EMU present; exact None count depends on python-docx defaults.
    assert all(img.sha256 for img in recipe.images)


def test_parse_steps_are_ordered_even_when_bulleted(tmp_path: Path) -> None:
    """Steps list items are marked ordered regardless of source list style."""
    docx_path = tmp_path / "steps_bullet.docx"
    doc = Document()
    doc.add_paragraph("Tarte")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Étaler la pâte.", style="List Bullet")
    doc.add_paragraph("Cuire.", style="List Bullet")
    doc.save(str(docx_path))

    stub = RecipeStub(
        recipe_id="steps_bullet",
        source_path=docx_path,
        section_name="",
        is_legacy=False,
    )
    recipe = parse_recipe(stub, tmp_path / "images")
    step_lists = [b for b in recipe.blocks_for("steps") if b.kind == "list"]
    assert len(step_lists) == 2
    assert all(b.is_ordered_list for b in step_lists)
