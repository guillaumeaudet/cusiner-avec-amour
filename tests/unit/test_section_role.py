"""Tests for the section-role inference helper."""

from docbuilder.ir import Recipe, fold_accent, infer_role


def test_style_name_aliases() -> None:
    assert infer_role("anything", "Titre 1", None) == "heading_1"
    assert infer_role("anything", "Titre", None) == "title"
    assert infer_role("anything", "Heading 1", None) == "heading_1"
    assert infer_role("anything", "Title", None) == "title"
    assert infer_role("anything", "Heading 2", None) == "heading_2"


def test_outline_level_fallback() -> None:
    assert infer_role("anything", "Normal", 0) == "title"
    assert infer_role("anything", "Normal", 1) == "heading_1"
    assert infer_role("anything", "Normal", 2) == "heading_2"


def test_text_synonyms_ingredients() -> None:
    assert infer_role("Ingrédients", "Normal", None) == "ingredients"
    assert infer_role("ingredients", "Normal", None) == "ingredients"
    assert infer_role("INGREDIENT", "Normal", None) == "ingredients"


def test_leading_word_matches_compound_headings() -> None:
    """Headings that start with a synonym count as the matching section."""
    assert infer_role("Ingrédients de la salade", "Heading 1", None) == "ingredients"
    assert infer_role("Ingrédients Gâteau", "Title", None) == "ingredients"
    assert infer_role("Ingrédient pour le poulet", "Titre 1", None) == "ingredients"
    assert infer_role("Préparation de la sauce", "Normal", None) == "steps"
    assert infer_role("Ingrédients :", "Normal", None) == "ingredients"

    # The heading text never wins over a body paragraph's actual synonyms.
    assert infer_role("Salade d'orzo sucrée salée", "Normal", None) == "body"
    assert infer_role("RECETTE DE LISE", "Title", None) == "title"


def test_text_synonyms_steps() -> None:
    assert infer_role("Préparation", "Normal", None) == "steps"
    assert infer_role("Méthode", "Normal", None) == "steps"
    assert infer_role("Étapes", "Normal", None) == "steps"
    assert infer_role("Instructions", "Normal", None) == "steps"
    assert infer_role("method", "Normal", None) == "steps"


def test_text_synonyms_notes() -> None:
    assert infer_role("Remarques", "Normal", None) == "notes"
    assert infer_role("Notes", "Normal", None) == "notes"


def test_non_match_is_body() -> None:
    assert infer_role("Body paragraph", "Normal", None) == "body"


def test_section_text_overrides_style() -> None:
    # Section-heading text wins over generic styles so templates can identify
    # ingredients/steps/notes even when the source uses a title/heading style.
    assert infer_role("Ingrédients", "Titre 1", None) == "ingredients"
    assert infer_role("Ingrédients", "Title", None) == "ingredients"
    assert infer_role("Préparation", "Heading 1", None) == "steps"


def test_fold_accent() -> None:
    assert fold_accent("Ingrédients") == "ingredients"
    assert fold_accent("Méthode") == "methode"


def test_attribution_elided_apostrophe_prefixes() -> None:
    """Elided attributions ("RECETTE D'...") count as source attribution.

    Both straight and typographic apostrophes must match, whatever style
    the source document used (e.g. "RECETTE D'ÉDOUARD" typed with a U+2019
    in "Grill Cheese Pizza.docx").
    """
    from docbuilder.ir.section_role import is_source_attribution

    assert is_source_attribution("RECETTE DE CAROLE")
    assert is_source_attribution("RECETTE D'ÉDOUARD")
    assert is_source_attribution("RECETTE D’ÉDOUARD")
    assert is_source_attribution("recette d’edouard louerat-deslongchamps")
    # Not attributions: titles that merely start with a similar word.
    assert not is_source_attribution("Recette rapide")
    assert not is_source_attribution("Des recettes décadentes")


def test_recipe_json_round_trip() -> None:
    recipe = Recipe(recipe_id="x", source_path="/tmp/x.docx", title="T")
    restored = Recipe.model_validate_json(recipe.model_dump_json())
    assert restored.recipe_id == "x"
    assert restored.title == "T"
    assert restored.blocks == []
    assert restored.images == []


def test_blocks_for_accessor() -> None:
    from docbuilder.ir import Block

    recipe = Recipe(
        recipe_id="x",
        source_path="/tmp/x.docx",
        title="T",
        blocks=[Block(role="ingredients", text="a"), Block(role="steps", text="b")],
    )
    assert len(recipe.blocks_for("ingredients")) == 1
    assert recipe.blocks_for("notes") == []


def test_ingredient_part_heading() -> None:
    """Standalone "PARTIE n" lines start an ingredient sub-list group."""
    from docbuilder.ir.section_role import is_ingredient_part_heading

    assert is_ingredient_part_heading("PARTIE 1")
    assert is_ingredient_part_heading("PARTIE 2")
    assert is_ingredient_part_heading("Partie 3")
    assert is_ingredient_part_heading("  partie 1  ")
    assert not is_ingredient_part_heading("Ingrédients")
    assert not is_ingredient_part_heading("PARTIE")
    assert not is_ingredient_part_heading("partie de nos beaux souvenirs")
    assert not is_ingredient_part_heading("½ tasse d'eau tiède")
    assert not is_ingredient_part_heading("")
    assert not is_ingredient_part_heading(None)
