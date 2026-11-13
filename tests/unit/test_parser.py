"""Parser tests against golden .docx fixtures."""

from pathlib import Path

import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt as DocxPt
from docx.shared import RGBColor as DocxRGB

from docbuilder.config import Config, ItemSpacingConfig, SourceConfig
from docbuilder.ingest.book_tree import RecipeStub
from docbuilder.ir import Recipe
from docbuilder.ir.models import Block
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


def test_parse_skips_blank_title_batches(tmp_path: Path) -> None:
    """Leading whitespace-only paragraphs never become the title."""
    doc = Document()
    blank = doc.add_paragraph()
    blank.add_run("\n")
    doc.add_paragraph("")  # whitespace-free but empty
    titled = doc.add_paragraph("Popsicle au Jello")
    titled.style = doc.styles["Title"]
    path = tmp_path / "blank_title.docx"
    doc.save(str(path))

    stub = RecipeStub(
        recipe_id="blank_title",
        source_path=path,
        section_name="Bonus",
        is_legacy=False,
    )
    recipe = parse_recipe(stub, tmp_path / "imgs")
    assert recipe.title == "Popsicle au Jello"


def test_parse_attribution_and_run_on_titles(tmp_path: Path) -> None:
    """Corpus patterns: credit lines never win; split titles are joined."""
    tmp = tmp_path / "imgs"

    # A: Titre-styled title followed by a Titre-styled attribution line.
    doc = Document()
    doc.add_paragraph("Popsicle au Jello").style = doc.styles["Title"]
    doc.add_paragraph().style = doc.styles["Title"]
    credit = doc.add_paragraph("RECETTE DE CAROLE")
    credit.style = doc.styles["Title"]
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Sel", style="List Bullet")
    pa = tmp_path / "attribution.docx"
    doc.save(str(pa))
    recipe = parse_recipe(
        RecipeStub(recipe_id="attribution", source_path=pa, section_name="", is_legacy=False),
        tmp,
    )
    assert recipe.title == "Popsicle au Jello"

    # B: doc-level title split across same-size runs, credit line in-between
    # an inner Titre-styled sub-heading ("Sauce du Diable").
    doc = Document()
    empty = doc.add_paragraph()
    empty.style = doc.styles["Title"]
    t1 = doc.add_paragraph()
    t1.add_run("Sauce pour ").font.size = DocxPt(32)
    t2 = doc.add_paragraph()
    t2.add_run("fondue").font.size = DocxPt(32)
    credit = doc.add_paragraph("RECETTE DE CAROLE")
    credit.style = doc.styles["Title"]
    sub = doc.add_paragraph("Sauce du Diable")
    sub.style = doc.styles["Title"]
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Ail", style="List Bullet")
    pb = tmp_path / "run_on.docx"
    doc.save(str(pb))
    recipe = parse_recipe(
        RecipeStub(recipe_id="run_on", source_path=pb, section_name="", is_legacy=False),
        tmp,
    )
    assert recipe.title == "Sauce pour fondue"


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


def _parse(tmp_path: Path, doc: Document, name: str = "sample"):
    docx_path = tmp_path / f"{name}.docx"
    doc.save(str(docx_path))
    stub = RecipeStub(
        recipe_id=name,
        source_path=docx_path,
        section_name="",
        is_legacy=False,
    )
    return parse_recipe(stub, tmp_path / "images")


def test_title_page_marker_parsed_and_stripped(tmp_path: Path) -> None:
    """A trailing "(2 pages)" title marker becomes a hint, never display text."""
    doc = Document()
    doc.add_paragraph("Cipaille aux bleuets (2 pages)")
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Bleuets", style="List Bullet")

    recipe = _parse(tmp_path, doc, name="marker")
    assert recipe.title == "Cipaille aux bleuets"
    assert recipe.page_hint == 2
    title_block = recipe.blocks[0]
    assert title_block.role == "title"
    assert "(2 pages)" not in title_block.text
    assert all("(2 pages)" not in run.text for run in title_block.runs)


def test_title_page_marker_french_nbsp_and_plural(tmp_path: Path) -> None:
    """3 pages / NBSP variants parse the same way."""
    doc = Document()
    doc.add_paragraph("Soupe aux pois\u00a0(3 pages)")
    recipe = _parse(tmp_path, doc, name="nbps")
    assert recipe.title == "Soupe aux pois"
    assert recipe.page_hint == 3


def test_title_without_marker_has_no_page_hint(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Popsicle au Jello")
    doc.add_paragraph("(le meilleur) souvenir")

    recipe = _parse(tmp_path, doc, name="plain")
    assert recipe.title == "Popsicle au Jello"
    assert recipe.page_hint is None


def test_marker_only_title_keeps_display_text(tmp_path: Path) -> None:
    """ "(2 pages)" with nothing before it keeps its text and drops the hint."""
    doc = Document()
    doc.add_paragraph("(2 pages)")

    recipe = _parse(tmp_path, doc, name="only_marker")
    assert recipe.title == "(2 pages)"
    assert recipe.page_hint is None


def test_page_hint_from_filename(tmp_path: Path) -> None:
    """The corpus carries the marker in the file name, not in the title text."""
    doc = Document()
    doc.add_paragraph("Pain blanc maison")
    doc.add_paragraph("RECETTE DE RÉJEANNE")
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Farine", style="List Bullet")

    recipe = _parse(tmp_path, doc, name="Pain blanc maison (2 pages)")
    assert recipe.title == "Pain blanc maison"
    assert recipe.page_hint == 2
    assert all("(2 pages)" not in b.text for b in recipe.blocks)


def test_filename_without_marker_has_no_page_hint(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Popsicle au Jello")

    recipe = _parse(tmp_path, doc, name="Popsicle au Jello")
    assert recipe.title == "Popsicle au Jello"
    assert recipe.page_hint is None


def test_source_page_geometry_parsed(tmp_path: Path) -> None:
    """The body section's page size + margins land on the Recipe IR."""
    doc = Document()
    doc.add_paragraph("Popsicle au Jello")
    section = doc.sections[0]
    section.top_margin = DocxPt(72)  # 1in
    recipe = _parse(tmp_path, doc)
    src = recipe.source_page
    assert src is not None
    assert src.page_w_in == 8.5
    assert src.page_h_in == 11.0
    assert src.top_in == 1.0
    assert src.usable_height_in == 9.0


def test_effective_formatting_from_paragraph_style(tmp_path: Path) -> None:
    """A paragraph style's run properties apply when runs have no direct formatting."""
    doc = Document()
    style = doc.styles.add_style("RecipeTitle", 1)  # 1 = paragraph style
    style.font.name = "Georgia"
    style.font.size = DocxPt(14)
    style.font.color.rgb = DocxRGB(0x12, 0x34, 0x56)
    style.font.bold = True
    doc.add_paragraph("Tarte aux pommes", style="RecipeTitle")

    recipe = _parse(tmp_path, doc)
    title_block = next(b for b in recipe.blocks if b.role == "title")
    run = title_block.runs[0]
    assert run.font_name == "Georgia"
    assert run.font_size_pt == 14.0
    assert run.color == "#123456"
    assert run.bold is True


def test_effective_run_defaults_from_doc_defaults(tmp_path: Path) -> None:
    """Every run resolves docDefaults: w:sz 22 → 11.0pt and the theme minor font."""
    doc = Document()
    doc.add_paragraph("Tarte aux pommes")

    recipe = _parse(tmp_path, doc)
    for block in recipe.blocks:
        for run in block.runs:
            assert run.font_size_pt == 11.0
            assert run.font_name is not None


def test_paragraph_alignment(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Gauche")
    doc.add_paragraph("Centré")
    doc.add_paragraph("Droite")
    doc.paragraphs[1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.paragraphs[2].alignment = WD_ALIGN_PARAGRAPH.RIGHT

    recipe = _parse(tmp_path, doc)
    alignments = [b.alignment for b in recipe.blocks if b.kind == "text"]
    assert alignments == [None, "center", "right"]


def test_paragraph_line_spacing(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Multiple")
    doc.add_paragraph("Exact")
    doc.paragraphs[0].paragraph_format.line_spacing = 1.5
    doc.paragraphs[1].paragraph_format.line_spacing = DocxPt(18)

    recipe = _parse(tmp_path, doc)
    text_blocks = [b for b in recipe.blocks if b.kind == "text" and b.text in {"Multiple", "Exact"}]
    by_text = {b.text: b for b in text_blocks}
    assert by_text["Multiple"].line_spacing == 1.5
    assert by_text["Multiple"].line_spacing_exact_pt is None
    assert by_text["Exact"].line_spacing_exact_pt == 18.0


def test_paragraph_spacing_before_after(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Marge")
    doc.paragraphs[0].paragraph_format.space_before = DocxPt(6)
    doc.paragraphs[0].paragraph_format.space_after = DocxPt(12)

    recipe = _parse(tmp_path, doc)
    block = next(b for b in recipe.blocks if b.text == "Marge")
    assert block.space_before_pt == 6.0
    assert block.space_after_pt == 12.0


def test_page_break_run_of_empty_paragraph_flags_next_block(tmp_path: Path) -> None:
    """A break-only paragraph (Ctrl+Enter) starts the next paragraph on a page."""
    from docx.enum.text import WD_BREAK

    doc = Document()
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("sel")
    doc.add_paragraph()  # break-only paragraph, as Word inserts via Ctrl+Enter
    doc.paragraphs[2].add_run().add_break(WD_BREAK.PAGE)
    doc.add_paragraph("Préparation")

    recipe = _parse(tmp_path, doc)
    by_text = {b.text: b for b in recipe.blocks if b.text}
    assert by_text["Ingrédients"].page_break_before is False
    assert by_text["sel"].page_break_before is False
    assert by_text["Préparation"].page_break_before is True


def test_page_break_run_at_end_of_paragraph_flags_next(tmp_path: Path) -> None:
    """A break run after a paragraph's own text turns the page after it."""
    from docx.enum.text import WD_BREAK

    doc = Document()
    doc.add_paragraph("Suite de la liste")
    doc.paragraphs[0].add_run().add_break(WD_BREAK.PAGE)
    doc.add_paragraph("Notes")

    recipe = _parse(tmp_path, doc)
    by_text = {b.text: b for b in recipe.blocks if b.text}
    assert by_text["Suite de la liste"].page_break_before is False
    assert by_text["Notes"].page_break_before is True


def test_page_break_before_property_flags_its_own_block(tmp_path: Path) -> None:
    """The "page break before" paragraph property marks that paragraph."""
    doc = Document()
    doc.add_paragraph("Étapes")
    doc.add_paragraph("Cuire.")
    doc.paragraphs[1].paragraph_format.page_break_before = True

    recipe = _parse(tmp_path, doc)
    by_text = {b.text: b for b in recipe.blocks if b.text}
    assert by_text["Étapes"].page_break_before is False
    assert by_text["Cuire."].page_break_before is True


# ---------------------------------------------------------------------------
# Title spacing normalization (config.templates.title_spacing)
# ---------------------------------------------------------------------------


def _title_config(mode: str, recipes: list[str] | None = None) -> Config:
    config = Config(source=SourceConfig(root=Path("data")))
    config.templates.title_spacing = mode
    if recipes is not None:
        config.templates.title_spacing_recipes = recipes
    return config


def _spacing_doc() -> Document:
    """A title carrying direct spacing outside the corpus Title-style
    pattern (0pt before / 1.15 line), as authored in some source files."""
    doc = Document()
    para = doc.add_paragraph("Popsicle au Jello")
    para.paragraph_format.space_before = DocxPt(0)
    para.paragraph_format.line_spacing = 1.15
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Jello", style="List Bullet")
    return doc


def _parse_with_config(tmp_path: Path, doc: Document, config: Config | None) -> Recipe:
    docx_path = tmp_path / "sample.docx"
    doc.save(str(docx_path))
    stub = RecipeStub(recipe_id="sample", source_path=docx_path, section_name="", is_legacy=False)
    return parse_recipe(stub, tmp_path / "images", config)


def test_font_remap_substitutes_run_fonts(tmp_path: Path) -> None:
    """[font_remap] swaps run font names at parse time (IR level).

    The IR carries the new face downstream, so layout estimation, the HTML
    preview and the PPTX all measure and draw it consistently. Matching is
    case-insensitive.
    """
    doc = Document()
    para = doc.add_paragraph("Tarte aux pommes")
    run = para.add_run("Farine")
    run.font.name = "georgia"

    config = Config(source=SourceConfig(root=Path("data")), font_remap={"georgia": "Arial"})
    recipe = _parse_with_config(tmp_path, doc, config)
    farine = next(r for block in recipe.blocks for r in block.runs if r.text == "Farine")
    assert farine.font_name == "Arial"


def test_font_remap_leaves_other_fonts_alone(tmp_path: Path) -> None:
    """Fonts not in the table pass through unchanged."""
    doc = Document()
    para = doc.add_paragraph("Tarte aux pommes")
    run = para.add_run("Farine")
    run.font.name = "Calibri"

    config = Config(source=SourceConfig(root=Path("data")), font_remap={"georgia": "Arial"})
    recipe = _parse_with_config(tmp_path, doc, config)
    farine = next(r for block in recipe.blocks for r in block.runs if r.text == "Farine")
    assert farine.font_name == "Calibri"


def test_title_spacing_off_keeps_source(tmp_path: Path) -> None:
    """Without the policy, the source's own title spacing stands."""
    recipe = _parse_with_config(tmp_path, _spacing_doc(), None)
    title = recipe.blocks[0]
    assert title.role == "title"
    assert title.space_before_pt == 0.0
    assert title.line_spacing == 1.15


def test_title_spacing_all_normalizes(tmp_path: Path) -> None:
    """Policy "all" gives the title the canonical Title-style spacing."""
    recipe = _parse_with_config(tmp_path, _spacing_doc(), _title_config("all"))
    title = recipe.blocks[0]
    assert title.role == "title"
    assert title.space_before_pt == 5.0
    assert title.line_spacing == 1.0
    assert title.line_spacing_exact_pt is None
    # Only paragraph spacing is touched: text and runs stay faithful.
    assert title.text == "Popsicle au Jello"
    assert title.runs[0].text == "Popsicle au Jello"


def test_title_spacing_exact_line_spacing_replaced(tmp_path: Path) -> None:
    """An exact line-height override on the title clears in favor of 1.0×."""
    doc = Document()
    para = doc.add_paragraph("Popsicle au Jello")
    para.paragraph_format.line_spacing = DocxPt(18)  # exact 18pt
    recipe = _parse_with_config(tmp_path, doc, _title_config("all"))
    title = recipe.blocks[0]
    assert title.line_spacing == 1.0
    assert title.line_spacing_exact_pt is None


def test_title_spacing_allowlist_matches_recipe_id(tmp_path: Path) -> None:
    """Policy "allowlist" normalizes only the listed recipe_ids."""
    listed = _parse_with_config(tmp_path, _spacing_doc(), _title_config("allowlist", ["sample"]))
    assert listed.blocks[0].space_before_pt == 5.0
    assert listed.blocks[0].line_spacing == 1.0

    other = _parse_with_config(
        tmp_path, _spacing_doc(), _title_config("allowlist", ["autre recette"])
    )
    assert other.blocks[0].space_before_pt == 0.0
    assert other.blocks[0].line_spacing == 1.15


def test_title_spacing_merges_and_normalizes_all_pieces(tmp_path: Path) -> None:
    """A same-size split title (explicit sizes) merges and normalizes."""
    doc = Document()
    t1 = doc.add_paragraph()
    t1.add_run("Sauce pour ").font.size = DocxPt(32)
    p1 = t1.paragraph_format
    p1.space_before = DocxPt(0)
    p1.line_spacing = 1.15
    t2 = doc.add_paragraph()
    t2.add_run("fondue").font.size = DocxPt(32)
    p2 = t2.paragraph_format
    p2.space_before = DocxPt(24)
    p2.line_spacing = 1.5
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Ail", style="List Bullet")

    recipe = _parse_with_config(tmp_path, doc, _title_config("all"))
    assert recipe.title == "Sauce pour fondue"
    # The pieces merged into one displayed block: one paragraph, all runs.
    title_blocks = [b for b in recipe.blocks[:2] if b.role == "title"]
    assert len(title_blocks) == 1
    title = title_blocks[0]
    assert title.space_before_pt == 5.0
    assert title.line_spacing == 1.0
    assert [run.text for run in title.runs] == ["Sauce pour ", "fondue"]


def test_title_spacing_merges_style_split_title(tmp_path: Path) -> None:
    """Title-styled wrapped lines ("Vinaigrette " / "secrète pour " / ...)
    merge into a single flowing title instead of stacked headings."""
    doc = Document()
    doc.add_paragraph("Vinaigrette ", style="Title")
    doc.add_paragraph("secrète pour ", style="Title")
    doc.add_paragraph("salade de chou", style="Title")
    doc.add_paragraph("RECETTE DE CAROLE")
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Mayonnaise", style="List Bullet")

    recipe = _parse_with_config(tmp_path, doc, _title_config("all"))
    assert recipe.title == "Vinaigrette secrète pour salade de chou"
    title_blocks = [b for b in recipe.blocks[:4] if b.role == "title"]
    assert len(title_blocks) == 1
    title = title_blocks[0]
    assert title.runs[0].text == "Vinaigrette "
    assert title.space_before_pt == 5.0
    assert title.line_spacing == 1.0


def test_title_spacing_merges_spaceless_wrap(tmp_path: Path) -> None:
    """Wrap boundaries without a space ("Boulettes aux " / "carottes et aux"
    / "tomates" — the export dropped it) still merge into one title."""
    doc = Document()
    doc.add_paragraph("Boulettes aux ", style="Title")
    doc.add_paragraph("carottes et aux", style="Title")
    doc.add_paragraph("tomates", style="Title")
    doc.add_paragraph("RECETTE DE FLORENCE")
    doc.add_paragraph("Ingrédients")

    recipe = _parse_with_config(tmp_path, doc, _title_config("all"))
    assert recipe.title == "Boulettes aux carottes et aux tomates"
    assert len([b for b in recipe.blocks[:3] if b.role == "title"]) == 1
    # The missing wrap space is supplied at the boundary.
    title = recipe.blocks[0]
    assert title.text == "Boulettes aux carottes et aux tomates"


def test_title_spacing_attribution_stops_merge(tmp_path: Path) -> None:
    """An attribution line demoted to body breaks the contiguous run."""
    doc = Document()
    doc.add_paragraph("Limonade ", style="Title")
    doc.add_paragraph("maison", style="Title")
    doc.add_paragraph("RECETTE DE ROLAND", style="Title")
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Citron", style="List Bullet")

    recipe = _parse_with_config(tmp_path, doc, _title_config("all"))
    assert recipe.title == "Limonade maison"
    assert len([b for b in recipe.blocks[:3] if b.role == "title"]) == 1


def test_title_spacing_off_keeps_split_pieces(tmp_path: Path) -> None:
    """Faithful mode never merges: pieces flow from the source 1:1.

    The pieces' own trailing alignment spaces are the one exception: the
    IR whitespace pass trims block tails (they wrap into blank rendered
    lines), so a piece ends at its last visible character.
    """
    doc = Document()
    doc.add_paragraph("Vinaigrette ", style="Title")
    doc.add_paragraph("secrète pour ", style="Title")
    doc.add_paragraph("salade de chou", style="Title")
    doc.add_paragraph("Ingrédients")

    recipe = _parse_with_config(tmp_path, doc, None)
    assert all(b.role == "title" for b in recipe.blocks[:3])
    assert recipe.blocks[1].text == "secrète pour"


def test_title_spacing_loose_attribution_stops_merge(tmp_path: Path) -> None:
    """A short "RECETTE ..." line typed in title style is never a piece.

    "RECETTE MARGUERITE" escapes the strict attribution prefixes ("recette
    de", "recette d'", ...), so the demotion pass skips it; without the
    loose merge stop, the style scan would glue it onto the title, hiding
    it from the render-time provenance grouping (and its color remap).
    """
    doc = Document()
    doc.add_paragraph("Sucre à la crème", style="Title")
    doc.add_paragraph("RECETTE MARGUERITE", style="Title")
    doc.add_paragraph("Ingrédients")

    recipe = _parse_with_config(tmp_path, doc, _title_config("all"))
    assert recipe.title == "Sucre à la crème"
    roles = [b.role for b in recipe.blocks[:2]]
    assert roles == ["title", "title"]
    assert recipe.blocks[0].text == "Sucre à la crème"
    assert recipe.blocks[1].text.strip() == "RECETTE MARGUERITE"


def test_title_spacing_provenance_in_paragraph_stops_label(tmp_path: Path) -> None:
    """A one-paragraph header with soft breaks: the label drops the
    provenance line instead of carrying it ("...\\nRECETTE DE GUILLAUME")."""
    doc = Document()
    para = doc.add_paragraph(style="Title")
    para.add_run("Pâté chinois ")
    para.add_run("aux lentilles")
    para.add_run("\nRECETTE DE GUILLAUME")
    doc.add_paragraph("Ingrédients")

    recipe = _parse_with_config(tmp_path, doc, _title_config("all"))
    assert recipe.title == "Pâté chinois aux lentilles"


def test_parse_ignores_color_remap(tmp_path: Path) -> None:
    """The parser stays source-faithful: color remapping happens at render
    time (provenance grouping / TOC), never in the IR."""
    doc = Document()
    title = doc.add_paragraph("Popsicle au Jello")
    title.style = doc.styles["Title"]
    title.runs[0].font.color.rgb = DocxRGB(0xF7, 0x5D, 0x5D)
    doc.add_paragraph("Ingrédients")

    config = Config(source=SourceConfig(root=Path("data")), color_remap={"#f75d5d": "#f75d4d"})
    recipe = _parse_with_config(tmp_path, doc, config)
    title_block = next(b for b in recipe.blocks if b.role == "title")
    assert title_block.runs[0].color == "#F75D5D"


def _add_numbered_paragraph(doc: Document, text: str, num_id: int) -> None:
    """Add a plain paragraph carrying a direct ``w:numPr`` (numId only)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    p = doc.add_paragraph(text)
    pPr = p._p.get_or_add_pPr()
    numPr = OxmlElement("w:numPr")
    numId = OxmlElement("w:numId")
    numId.set(qn("w:val"), str(num_id))
    numPr.append(numId)
    pPr.append(numPr)


def test_parse_numbering_refs_parses_abstract_sharing_and_override() -> None:
    """numIds sharing an abstractNum share the counter; startOverride isolates."""
    from docbuilder.ir.parser import _parse_numbering_refs

    blob = (
        '<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:num w:numId="1"><w:abstractNumId w:val="5"/></w:num>'
        '<w:num w:numId="2"><w:abstractNumId w:val="5"/>'
        '<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>'
        '<w:num w:numId="3"><w:abstractNumId w:val="7"/></w:num>'
        "</w:numbering>"
    ).encode()
    refs = _parse_numbering_refs(blob)
    assert refs["1"] == "abs:5"
    assert refs["2"] == "num:2"  # startOverride: a counter of its own
    assert refs["3"] == "abs:7"


def test_list_kind_captures_effective_numbering_ref() -> None:
    """A direct w:numPr resolves its abstract (with a per-num fallback)."""
    from docbuilder.ir.parser import _list_kind

    doc = Document()
    _add_numbered_paragraph(doc, "étape une", 7)

    is_list, is_ordered, ref = _list_kind(doc.paragraphs[0], {"7": "abs:2"})
    assert (is_list, is_ordered, ref) == (True, False, "abs:2")

    # Unknown numId (numbering.xml absent or trimmed): the numId itself.
    is_list, is_ordered, ref = _list_kind(doc.paragraphs[0], {})
    assert (is_list, is_ordered, ref) == (True, False, "num:7")

    # Style-only lists keep the None fallback (one running sequence).
    doc.add_paragraph("étape deux", style="List Number")
    is_list, is_ordered, ref = _list_kind(doc.paragraphs[1], {})
    assert (is_list, is_ordered, ref) == (True, True, None)


def test_parse_recipe_captures_distinct_source_sub_lists(tmp_path: Path) -> None:
    """A salade-shaped recipe keeps one ref per preparation sub-list."""
    doc = Document()
    doc.add_paragraph("Salade du jardin")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Les noix")  # plain sub-heading inherits the steps role
    _add_numbered_paragraph(doc, "Tapisser la plaque.", 2)
    _add_numbered_paragraph(doc, "Porter à ébullition.", 2)
    doc.add_paragraph("La vinaigrette")
    _add_numbered_paragraph(doc, "Mélanger le tout.", 3)
    doc.add_paragraph("Le montage")
    _add_numbered_paragraph(doc, "Laver la salade.", 4)
    _add_numbered_paragraph(doc, "Parsemer de noix.", 4)

    recipe = _parse_with_config(tmp_path, doc, None)
    ordered = [b for b in recipe.blocks if b.role == "steps" and b.is_ordered_list]
    refs = [b.numbering_ref for b in ordered]
    assert len(refs) == 5 and all(refs)
    # Same source list ⟹ same identity; each new sub-list has its own.
    assert refs[0] == refs[1] and refs[3] == refs[4]
    assert len({refs[0], refs[2], refs[3]}) == 3


# ---------------------------------------------------------------------------
# Section breaks (w:pPr/w:sectPr)
# ---------------------------------------------------------------------------


def _add_sect_pr(paragraph, type_val: str | None = None) -> None:
    """Append an inline ``w:sectPr`` (ends a section) to a paragraph.

    ``type_val=None`` reproduces Word's default: the break paginates like
    Ctrl+Enter ("next page").
    """
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    sect = OxmlElement("w:sectPr")
    if type_val:
        element = OxmlElement("w:type")
        element.set(qn("w:val"), type_val)
        sect.append(element)
    page_sz = OxmlElement("w:pgSz")
    page_sz.set(qn("w:w"), "12240")
    page_sz.set(qn("w:h"), "15840")
    sect.append(page_sz)
    margins = OxmlElement("w:pgMar")
    for attr, value in (
        ("w:top", "1440"),
        ("w:bottom", "1440"),
        ("w:left", "1440"),
        ("w:right", "1440"),
        ("w:header", "720"),
        ("w:footer", "720"),
    ):
        margins.set(qn(attr), value)
    sect.append(margins)
    cols = OxmlElement("w:cols")
    cols.set(qn("w:num"), "1")
    sect.append(cols)
    paragraph._p.get_or_add_pPr().append(sect)


def test_next_page_section_break_flags_next_block(tmp_path: Path) -> None:
    """A next-page section break paginates the way Word does: the block
    after it starts the new page when the section that follows the break
    is itself typed to begin a fresh page (here the final section, whose
    missing w:type is Word's nextPage default)."""
    doc = Document()
    doc.add_paragraph("Gâteau X")
    doc.add_paragraph("RECETTE DE CAROLE")
    doc.add_paragraph()  # empty paragraph closes the header section
    _add_sect_pr(doc.paragraphs[-1], "nextPage")
    doc.add_paragraph("Ingrédients")

    recipe = _parse(tmp_path, doc)
    by_text = {b.text: b for b in recipe.blocks if b.text}
    assert by_text["Gâteau X"].page_break_before is False
    assert by_text["RECETTE DE CAROLE"].page_break_before is False
    assert by_text["Ingrédients"].page_break_before is True


def test_next_page_boundary_is_not_a_turn_when_next_section_is_continuous(
    tmp_path: Path,
) -> None:
    """A nextPage-default header-section boundary does not turn the page
    when the section that follows is explicitly continuous: a section's
    start type lives in the sectPr that ENDS it, so the re-flowed
    two-column ingredient flow proves the content keeps running on the
    same page (Bavettes braisées à la bière et aux oignons pour
    mijoteuse (2 pages).docx, Porc à la vietnamienne (2 pages).docx…)."""
    doc = Document()
    doc.add_paragraph("Gâteau X")
    doc.add_paragraph("RECETTE DE CAROLE")
    doc.add_paragraph()  # empty paragraph closes the header section
    _add_sect_pr(doc.paragraphs[-1])  # no w:type → nextPage default
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Sucre", style="List Bullet")
    # The ingredient section ends with its own sectPr: continuous — the
    # flow never left the page.
    _add_sect_pr(doc.paragraphs[-1], "continuous")

    recipe = _parse(tmp_path, doc)
    by_text = {b.text: b for b in recipe.blocks if b.text}
    assert by_text["Ingrédients"].page_break_before is False
    assert by_text["Sucre"].page_break_before is False


def test_section_break_type_default_is_a_page_turn(tmp_path: Path) -> None:
    """A sectPr without w:type paginates (Word's nextPage default): the
    section that follows the break is the final one here, whose own
    missing w:type is also the nextPage default."""
    doc = Document()
    doc.add_paragraph("Salade César")
    doc.add_paragraph("Cuire.")
    doc.add_paragraph()
    _add_sect_pr(doc.paragraphs[-1])  # no w:type
    doc.add_paragraph("Notes")

    recipe = _parse(tmp_path, doc)
    by_text = {b.text: b for b in recipe.blocks if b.text}
    assert by_text["Notes"].page_break_before is True


def test_continuous_section_break_is_not_a_page_turn(tmp_path: Path) -> None:
    """A continuous section break only re-flows (two-column ingredient
    sections): the flow keeps running on the same page. The section after
    the break ends with its own continuous sectPr — the corpus shape
    (items … last item + sectPr continuous, cols=2)."""
    doc = Document()
    doc.add_paragraph("Tarte au sucre")
    doc.add_paragraph("Pâte", style="List Bullet")
    doc.add_paragraph()  # section re-flow starts below (continuous)
    _add_sect_pr(doc.paragraphs[-1], "continuous")
    doc.add_paragraph("Sucre", style="List Bullet")
    doc.add_paragraph("Cuire.", style="List Number")
    _add_sect_pr(doc.paragraphs[-1], "continuous")

    recipe = _parse(tmp_path, doc)
    assert not any(b.page_break_before for b in recipe.blocks)


def test_even_page_section_break_turns_the_page(tmp_path: Path) -> None:
    """everyPage/evenPage/oddPage section breaks paginate too: the section
    that follows the boundary is typed evenPage in its own sectPr."""
    doc = Document()
    doc.add_paragraph("Chapelier")
    doc.add_paragraph()
    _add_sect_pr(doc.paragraphs[-1], "continuous")  # boundary, not the turn
    doc.add_paragraph("La suite")
    doc.add_paragraph()
    _add_sect_pr(doc.paragraphs[-1], "evenPage")  # ends the "La suite" section

    recipe = _parse(tmp_path, doc)
    by_text = {b.text: b for b in recipe.blocks if b.text}
    assert by_text["La suite"].page_break_before is True


def test_parse_superscript_degree_run_normalizes(tmp_path: Path) -> None:
    """Word fakes "°" as "350 " + a superscript "o" run → real "°".

    The corpus stores temperatures this way (59 runs in data/Recettes);
    the temperature shape (digit before, F/C after) normalizes to the
    real degree sign so every temperature renders identically. The run
    keeps its own formatting; the superscript flag is dropped (° needs
    no raise).
    """
    doc = Document()
    para = doc.add_paragraph("Cuire à 350 ")
    run = para.add_run("o")
    run.font.superscript = True
    para.add_run("F pendant 30 minutes.")

    recipe = _parse(tmp_path, doc)
    runs = [r for block in recipe.blocks for r in block.runs]
    assert [r.text for r in runs] == ["Cuire à 350 ", "°", "F pendant 30 minutes."]
    assert [r.vert_align for r in runs] == [None, None, None]
    assert recipe.blocks[0].text == "Cuire à 350 °F pendant 30 minutes."


def test_parse_superscript_o_not_a_temperature_is_kept(tmp_path: Path) -> None:
    """A superscript "o" outside the temperature shape keeps its look."""
    doc = Document()
    para = doc.add_paragraph("Compter 3 ")
    run = para.add_run("o")
    run.font.superscript = True
    para.add_run(" lieux distincts.")

    recipe = _parse(tmp_path, doc)
    runs = [r for block in recipe.blocks for r in block.runs]
    assert [r.text for r in runs] == ["Compter 3 ", "o", " lieux distincts."]
    assert [r.vert_align for r in runs] == [None, "superscript", None]


def test_parse_plain_ordinal_runs_normalize(tmp_path: Path) -> None:
    """Plain º runs between a digit and F/C become "°" (Tarte aux oeufs shape)."""
    doc = Document()
    para = doc.add_paragraph("Cuire au four préchauffé d’avance à 450 ")
    para.add_run("º")
    para.add_run("F  10 minutes puis réduire le four à 350 ")

    recipe = _parse(tmp_path, doc)
    runs = [r for block in recipe.blocks for r in block.runs]
    assert runs[1].text == "°"
    assert recipe.blocks[0].text.startswith(
        "Cuire au four préchauffé d’avance à 450 °F  10 minutes"
    )


def test_parse_inline_degree_char_normalizes(tmp_path: Path) -> None:
    """ "78ºF." inside one run → "78°F." (Fromage maison shape)."""
    doc = Document()
    doc.add_paragraph("Chauffer à 78ºF. avec un thermomètre.")

    recipe = _parse(tmp_path, doc)
    assert recipe.blocks[0].text == "Chauffer à 78°F. avec un thermomètre."


def test_parse_subscript_run(tmp_path: Path) -> None:
    """w:vertAlign="subscript" round-trips through the IR too."""
    doc = Document()
    para = doc.add_paragraph("H")
    run = para.add_run("2")
    run.font.subscript = True
    para.add_run("O")

    recipe = _parse(tmp_path, doc)
    runs = [r for block in recipe.blocks for r in block.runs]
    assert [r.vert_align for r in runs] == [None, "subscript", None]


def test_parse_trailing_alignment_spaces_trimmed(tmp_path: Path) -> None:
    """Alignment-space padding at a block tail is trimmed (Brownies shape).

    The corpus pads ingredient lines with runs of spaces — the original
    two-column layout in Word ("¼ tasse de beurre" + 33 spaces). Word
    never shows them at a line end, but they wrap into blank rendered
    lines and inflate the slide layout's line-count estimates — the
    visible blank band before "Préparation". Only the block's tail is
    trimmed; interior spaces between runs are content and stay.
    """
    doc = Document()
    para = doc.add_paragraph()
    para.add_run("¼ tasse de beurre")
    para.add_run(" " * 33)
    doc.add_paragraph("1 tasse de sucre")

    recipe = _parse(tmp_path, doc)
    assert [r.text for r in recipe.blocks[0].runs] == ["¼ tasse de beurre", ""]
    assert recipe.blocks[0].text == "¼ tasse de beurre"
    assert recipe.blocks[1].text == "1 tasse de sucre"


def test_parse_interior_whitespace_runs_are_kept(tmp_path: Path) -> None:
    """A whitespace run between content runs is interior spacing, not a tail."""
    doc = Document()
    para = doc.add_paragraph()
    para.add_run("beurre")
    para.add_run("   ")
    para.add_run("2 oeufs")

    recipe = _parse(tmp_path, doc)
    assert [r.text for r in recipe.blocks[0].runs] == ["beurre", "   ", "2 oeufs"]
    assert recipe.blocks[0].text == "beurre   2 oeufs"


def test_parse_whitespace_only_block_collapses_to_empty(tmp_path: Path) -> None:
    """A pure-whitespace paragraph collapses to empty text (render-skipped)."""
    doc = Document()
    para = doc.add_paragraph()
    para.add_run("   ")
    doc.add_paragraph("Sucre", style="List Bullet")

    recipe = _parse(tmp_path, doc)
    assert recipe.blocks[0].text == ""
    assert [r.text for r in recipe.blocks[0].runs] == [""]


def _add_two_col_sect_pr(paragraph, type_val: str = "continuous") -> None:
    """Append an inline two-column ``w:sectPr`` (ends a 2-column section)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    sect = OxmlElement("w:sectPr")
    element = OxmlElement("w:type")
    element.set(qn("w:val"), type_val)
    sect.append(element)
    cols = OxmlElement("w:cols")
    cols.set(qn("w:num"), "2")
    sect.append(cols)
    paragraph._p.get_or_add_pPr().append(sect)


def test_source_section_metadata_tracks_columns(tmp_path: Path) -> None:
    """Each block carries its source section's index and column count.

    The corpus shape ("Pain blanc maison"): a single-column header section,
    a continuous TWO-column ingredient section spanning both "PARTIE n"
    lists, then the single-column steps tail.
    """
    doc = Document()
    doc.add_paragraph("Pain blanc maison")
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph()  # empty paragraph closes the single-column header section
    _add_sect_pr(doc.paragraphs[-1], "continuous")
    doc.add_paragraph("PARTIE 1")
    doc.add_paragraph("farine", style="List Bullet")
    doc.add_paragraph("PARTIE 2")
    doc.add_paragraph("sucre", style="List Bullet")
    _add_two_col_sect_pr(doc.paragraphs[-1])
    doc.add_paragraph("Préparation")
    doc.add_paragraph("mélanger", style="List Bullet")

    recipe = _parse(tmp_path, doc)
    by_text = {b.text: b for b in recipe.blocks if b.text}
    header = by_text["Pain blanc maison"]
    ingredients = by_text["Ingrédients"]
    partie_1 = by_text["PARTIE 1"]
    partie_2 = by_text["PARTIE 2"]
    farine = by_text["farine"]
    sucre = by_text["sucre"]
    preparation = by_text["Préparation"]

    # Header + "Ingrédients" live in the first (single-column) section.
    assert header.source_section == 0 and header.source_columns == 1
    assert ingredients.source_section == 0 and ingredients.source_columns == 1
    # Both PARTIE groups share the second section — two columns.
    assert partie_1.source_section == 1 and partie_1.source_columns == 2
    assert partie_2.source_section == 1 and partie_2.source_columns == 2
    assert farine.source_section == 1 and farine.source_columns == 2
    assert sucre.source_section == 1 and sucre.source_columns == 2
    # The steps tail flows in the body-level final section again.
    assert preparation.source_section == 2 and preparation.source_columns == 1


def test_source_section_metadata_defaults_without_sections(tmp_path: Path) -> None:
    """A document with no inline sectPr carries the defaults."""
    doc = Document()
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("sel", style="List Bullet")

    recipe = _parse(tmp_path, doc)
    by_text = {b.text: b for b in recipe.blocks if b.text}
    assert by_text["Ingrédients"].source_section == 0
    assert by_text["Ingrédients"].source_columns == 1


def test_parse_trailing_prose_section_kept_as_notes(tmp_path: Path) -> None:
    """A Heading-styled section after Préparation stays ("Bagatelle", "Astuces").

    Its text matches no section synonym, so without the trailing-section
    rule the heading and the prose typed under it inherit roles no render
    bucket collects — the content silently disappears.
    """
    doc = Document()
    doc.add_paragraph("Blanc-manger").style = doc.styles["Title"]
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("2 tasses de lait", style="List Bullet")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Cuire au bain-marie.", style="List Number")
    doc.add_paragraph("Bagatelle", style="Heading 1")
    doc.add_paragraph("On coupe le restant de gâteau en cubes.")

    recipe = _parse(tmp_path, doc)
    by_text = {b.text: b for b in recipe.blocks if b.text}
    assert by_text["Bagatelle"].role == "notes"
    assert by_text["On coupe le restant de gâteau en cubes."].role == "notes"


def test_parse_trailing_list_section_kept_as_ingredients(tmp_path: Path) -> None:
    """A trailing Heading-styled section holding list items renders as a
    second ingredient group ("Version Oncle Jacques" in "Galettes Sarrasin").
    """
    doc = Document()
    doc.add_paragraph("Galettes au sarrasin").style = doc.styles["Title"]
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("1 tasse de farine de sarrasin", style="List Bullet")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Mélanger.", style="List Number")
    doc.add_paragraph("Version Oncle Jacques", style="Heading 1")
    doc.add_paragraph("½ tasse de farine blanche", style="List Bullet")
    doc.add_paragraph("2 oeufs", style="List Bullet")

    recipe = _parse(tmp_path, doc)
    by_text = {b.text: b for b in recipe.blocks if b.text}
    assert by_text["Version Oncle Jacques"].role == "ingredients"
    assert by_text["½ tasse de farine blanche"].role == "ingredients"
    assert by_text["2 oeufs"].role == "ingredients"


def test_parse_title_zone_headings_not_rerouted(tmp_path: Path) -> None:
    """Heading-styled lines before the first main section keep their roles."""
    doc = Document()
    doc.add_paragraph("Popsicle au Jello").style = doc.styles["Title"]
    doc.add_paragraph("RECETTE DE CAROLE", style="Heading 1")
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Sel", style="List Bullet")

    recipe = _parse(tmp_path, doc)
    by_text = {b.text: b for b in recipe.blocks if b.text}
    assert by_text["RECETTE DE CAROLE"].role == "heading_1"
    assert by_text["Ingrédients"].role == "ingredients"


# ---------------------------------------------------------------------------
# List-item spacing normalization
# (config.templates.ingredient_spacing / steps_spacing)
# ---------------------------------------------------------------------------


def _item_config(mode: str, steps_mode: str | None = None) -> Config:
    config = Config(source=SourceConfig(root=Path("data")))
    config.templates.ingredient_spacing = mode
    if steps_mode is not None:
        config.templates.steps_spacing = steps_mode
    return config


def _mixed_spacing_doc() -> Document:
    """A corpus-shaped list whose items mix explicit and inherited spacing.

    Mirrors the source defect ("Brownies", "Moka de Noël"): some items
    explicitly zero their spacing while siblings carry a 6pt before (the
    document default the source's blank paragraphs inherit), so the
    vertical gaps inside one list vary item to item.
    """
    doc = Document()
    doc.add_paragraph("Brownies")
    doc.add_paragraph("Ingrédients")
    first = doc.add_paragraph("½ tasse de beurre", style="List Bullet")
    first.paragraph_format.space_before = DocxPt(6)
    second = doc.add_paragraph("1 tasse de sucre", style="List Bullet")
    second.paragraph_format.space_before = DocxPt(6)
    second.paragraph_format.space_after = DocxPt(0)
    third = doc.add_paragraph("2 oeufs", style="List Bullet")
    third.paragraph_format.space_before = DocxPt(0)
    third.paragraph_format.line_spacing = 1.0
    doc.add_paragraph("Préparation")
    step = doc.add_paragraph("Mélanger le beurre et le sucre.", style="List Number")
    step.paragraph_format.space_before = DocxPt(6)
    step.paragraph_format.space_after = DocxPt(4)
    doc.add_paragraph("Cuire 30 minutes.", style="List Number")
    return doc


def _item_by_text(recipe: Recipe, text: str) -> Block:
    return next(b for b in recipe.blocks if b.kind == "list" and b.text == text)


def test_item_spacing_normalize_uniform_gaps(tmp_path: Path) -> None:
    """Default config gives every list item the canonical uniform spacing.

    The mixed source spacing (6pt before on one item, 0pt on the next,
    a 1.0 line override) flattens to the corpus look ("Fèves au lard"):
    0pt gaps and 1.15 line spacing on every item. The run's first item
    keeps its source space-before (see the dedicated test below).
    """
    recipe = _parse_with_config(tmp_path, _mixed_spacing_doc(), _item_config("normalize"))
    for text in ("½ tasse de beurre", "1 tasse de sucre", "2 oeufs"):
        item = _item_by_text(recipe, text)
        assert item.space_after_pt == 0.0, text
        assert item.line_spacing == 1.15, text
        assert item.line_spacing_exact_pt is None, text
    assert _item_by_text(recipe, "1 tasse de sucre").space_before_pt == 0.0
    assert _item_by_text(recipe, "2 oeufs").space_before_pt == 0.0


def test_item_spacing_first_item_keeps_space_before(tmp_path: Path) -> None:
    """The run's first item keeps its source gap below the section heading.

    It is not a between-items gap; zeroing it would lift every list
    toward its heading and change recipes whose rhythm already matches
    the corpus look ("Fèves au lard").
    """
    recipe = _parse_with_config(tmp_path, _mixed_spacing_doc(), _item_config("normalize"))
    assert _item_by_text(recipe, "½ tasse de beurre").space_before_pt == 6.0
    # The steps flow's first item is likewise untouched.
    assert _item_by_text(recipe, "Mélanger le beurre et le sucre.").space_before_pt == 6.0


def test_item_spacing_blank_line_does_not_split_run(tmp_path: Path) -> None:
    """Blank lines inside a list don't restart the faithful-gap rule.

    The render skips blank lines and flows the items together, so a
    6pt item after a blank line would surface as an oversized between-
    items gap — it normalizes like every other item.
    """
    doc = Document()
    doc.add_paragraph("Fèves au lard")
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("2 tasses de haricots", style="List Bullet")
    doc.add_paragraph("", style="List Bullet")
    after_blank = doc.add_paragraph("1 petit oignon", style="List Bullet")
    after_blank.paragraph_format.space_before = DocxPt(6)

    recipe = _parse_with_config(tmp_path, doc, _item_config("normalize"))
    assert _item_by_text(recipe, "1 petit oignon").space_before_pt == 0.0


def test_item_spacing_steps_normalized(tmp_path: Path) -> None:
    """The steps flow normalizes too, and both policies toggle separately.

    ``steps_spacing = "off"`` keeps the steps' source spacing while the
    ingredients still normalize (and vice versa).
    """
    recipe = _parse_with_config(tmp_path, _mixed_spacing_doc(), _item_config("normalize"))
    assert _item_by_text(recipe, "Cuire 30 minutes.").space_before_pt == 0.0
    assert _item_by_text(recipe, "Cuire 30 minutes.").space_after_pt == 0.0

    recipe = _parse_with_config(
        tmp_path, _mixed_spacing_doc(), _item_config("normalize", steps_mode="off")
    )
    step = _item_by_text(recipe, "Mélanger le beurre et le sucre.")
    assert step.space_before_pt == 6.0
    assert step.space_after_pt == 4.0
    # Ingredients still normalize under the same config.
    assert _item_by_text(recipe, "2 oeufs").space_before_pt == 0.0

    recipe = _parse_with_config(
        tmp_path, _mixed_spacing_doc(), _item_config("off", steps_mode="normalize")
    )
    faithful = _parse_with_config(tmp_path, _mixed_spacing_doc(), None)
    # Ingredients keep their source spacing: identical to the faithful parse.
    for text in ("½ tasse de beurre", "1 tasse de sucre", "2 oeufs"):
        kept = _item_by_text(recipe, text)
        source = _item_by_text(faithful, text)
        assert (kept.space_before_pt, kept.space_after_pt, kept.line_spacing) == (
            source.space_before_pt,
            source.space_after_pt,
            source.line_spacing,
        ), text
    # ... while the steps flow still normalizes: the first step keeps its
    # source gap below the "Préparation" heading, the next one zeroes.
    assert _item_by_text(recipe, "Mélanger le beurre et le sucre.").space_before_pt == 6.0
    assert _item_by_text(recipe, "Cuire 30 minutes.").space_before_pt == 0.0


def test_item_spacing_off_keeps_source(tmp_path: Path) -> None:
    """``ingredient_spacing = "off"`` keeps each source's own spacing."""
    recipe = _parse_with_config(
        tmp_path, _mixed_spacing_doc(), _item_config("off", steps_mode="off")
    )
    assert _item_by_text(recipe, "½ tasse de beurre").space_before_pt == 6.0
    assert _item_by_text(recipe, "1 tasse de sucre").space_before_pt == 6.0
    assert _item_by_text(recipe, "1 tasse de sucre").space_after_pt == 0.0
    assert _item_by_text(recipe, "2 oeufs").line_spacing == 1.0


def test_item_spacing_custom_table_values(tmp_path: Path) -> None:
    """A {gap_pt, line_spacing} table carries custom canonical values.

    The visual gap between consecutive items is exactly ``gap_pt`` (the
    value rides on each item's space-after; follow-up items zero their
    space-before), and ``line_spacing`` replaces the 1.15 default.
    """
    config = _item_config("normalize")
    config.templates.ingredient_spacing = ItemSpacingConfig(gap_pt=3.0, line_spacing=1.3)
    recipe = _parse_with_config(tmp_path, _mixed_spacing_doc(), config)
    sucre = _item_by_text(recipe, "1 tasse de sucre")
    assert sucre.space_before_pt == 0.0
    assert sucre.space_after_pt == 3.0
    assert sucre.line_spacing == 1.3
    # The first item keeps its source space-before (the heading gap)…
    assert _item_by_text(recipe, "½ tasse de beurre").space_before_pt == 6.0
    # …and the steps flow keeps the corpus default (0pt gap, 1.15 line).
    assert _item_by_text(recipe, "Cuire 30 minutes.").space_after_pt == 0.0
    assert _item_by_text(recipe, "Cuire 30 minutes.").line_spacing == 1.15


def test_item_spacing_bare_number_shorthand(tmp_path: Path) -> None:
    """A bare number customizes the line spacing, keeping the 0pt gap."""
    config = _item_config("normalize")
    config.templates.ingredient_spacing = 1.25
    recipe = _parse_with_config(tmp_path, _mixed_spacing_doc(), config)
    oeufs = _item_by_text(recipe, "2 oeufs")
    assert oeufs.line_spacing == 1.25
    assert oeufs.space_before_pt == 0.0
    assert oeufs.space_after_pt == 0.0


def test_item_spacing_no_config_keeps_source(tmp_path: Path) -> None:
    """Parsing without a config (tests, tooling) stays faithful."""
    recipe = _parse_with_config(tmp_path, _mixed_spacing_doc(), None)
    assert _item_by_text(recipe, "½ tasse de beurre").space_before_pt == 6.0
    assert _item_by_text(recipe, "2 oeufs").line_spacing == 1.0


# ---------------------------------------------------------------------------
# Trailing-notes section spacing (config.templates.notes_spacing)
# ---------------------------------------------------------------------------


def _notes_config(mode: object) -> Config:
    config = Config(source=SourceConfig(root=Path("data")))
    config.templates.notes_spacing = mode
    return config


def _astuces_doc() -> Document:
    """A recipe whose trailing "Astuces" section rides the last step.

    Mirrors the corpus defect ("Blanc-manger et Bagatelle", "Crêpe à
    l'ancienne"): the trailing Heading-styled section follows the
    preparation steps with a zeroed gap on its heading, and its prose
    paragraphs carry their own mixed source spacing.
    """
    doc = Document()
    doc.add_paragraph("Blanc-manger").style = doc.styles["Title"]
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("2 tasses de lait", style="List Bullet")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Cuire au bain-marie.", style="List Number")
    heading = doc.add_paragraph("Bagatelle", style="Heading 1")
    heading.paragraph_format.space_before = DocxPt(0)
    doc.add_paragraph("On coupe le restant de gâteau en cubes.")
    prose = doc.add_paragraph("On sert froid.")
    prose.paragraph_format.space_before = DocxPt(6)
    return doc


def _notes_block_by_text(recipe: Recipe, text: str) -> Block:
    return next(b for b in recipe.blocks if b.role == "notes" and b.text.strip() == text)


def test_notes_spacing_normalize_sets_canonical_gap(tmp_path: Path) -> None:
    """Default config inserts the canonical gap above the trailing section.

    The "Bagatelle" heading — the section's first rendered block — gets
    ``space_before_pt = 12.0`` (one blank line) so the visual gap between
    the last preparation step and the section is exactly that, for the
    PPTX (paragraph space-before), the HTML preview (margin-top) and the
    height estimators alike. The section's own paragraphs keep their
    source spacing.
    """
    recipe = _parse_with_config(tmp_path, _astuces_doc(), _notes_config("normalize"))
    heading = _notes_block_by_text(recipe, "Bagatelle")
    assert heading.space_before_pt == pytest.approx(12.0)
    assert _notes_block_by_text(recipe, "On sert froid.").space_before_pt == 6.0


def test_notes_spacing_off_keeps_source(tmp_path: Path) -> None:
    """``notes_spacing = "off"`` keeps each source's own spacing."""
    recipe = _parse_with_config(tmp_path, _astuces_doc(), _notes_config("off"))
    assert _notes_block_by_text(recipe, "Bagatelle").space_before_pt == 0.0
    assert _notes_block_by_text(recipe, "On sert froid.").space_before_pt == 6.0


def test_notes_spacing_custom_gap(tmp_path: Path) -> None:
    """A table (or bare number) carries a custom canonical gap."""
    config = _notes_config("normalize")
    config.templates.notes_spacing = ItemSpacingConfig(gap_pt=18.0)
    recipe = _parse_with_config(tmp_path, _astuces_doc(), config)
    assert _notes_block_by_text(recipe, "Bagatelle").space_before_pt == pytest.approx(18.0)

    config.templates.notes_spacing = 6
    recipe = _parse_with_config(tmp_path, _astuces_doc(), config)
    assert _notes_block_by_text(recipe, "Bagatelle").space_before_pt == pytest.approx(6.0)


def test_notes_spacing_no_config_keeps_source(tmp_path: Path) -> None:
    """Parsing without a config (tests, tooling) stays faithful."""
    recipe = _parse_with_config(tmp_path, _astuces_doc(), None)
    assert _notes_block_by_text(recipe, "Bagatelle").space_before_pt == 0.0


def test_notes_spacing_header_note_untouched(tmp_path: Path) -> None:
    """Notes sections before the main recipe sections keep their spacing.

    A "Note" heading (a recognized synonym) opening a pre-section
    anecdote is header content, not a trailing section — the gap must
    not lift it away from the header chrome.
    """
    doc = Document()
    doc.add_paragraph("Popsicle au Jello").style = doc.styles["Title"]
    note_heading = doc.add_paragraph("Note", style="Heading 1")
    note_heading.paragraph_format.space_before = DocxPt(6)
    doc.add_paragraph("La recette vient de Tante Jeanne.")
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Jello", style="List Bullet")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Congeler.", style="List Number")

    recipe = _parse_with_config(tmp_path, doc, _notes_config("normalize"))
    assert _notes_block_by_text(recipe, "Note").space_before_pt == 6.0


def test_notes_spacing_notes_only_recipe_untouched(tmp_path: Path) -> None:
    """A recipe with no ingredient/steps section keeps its spacing.

    Nothing renders above the notes, so there is no step-to-section
    transition to fix. ("Note" is a recognized synonym, so the section
    lands in the notes bucket even without the trailing-section reroute.)
    """
    doc = Document()
    doc.add_paragraph("Conserves de tomates").style = doc.styles["Title"]
    heading = doc.add_paragraph("Note", style="Heading 1")
    heading.paragraph_format.space_before = DocxPt(2)
    doc.add_paragraph("Stériliser les pots.")

    recipe = _parse_with_config(tmp_path, doc, _notes_config("normalize"))
    assert _notes_block_by_text(recipe, "Note").space_before_pt == 2.0


def test_notes_spacing_two_trailing_sections_each_get_the_gap(tmp_path: Path) -> None:
    """Every notes run that follows a main section gets its own gap.

    Two Heading-styled trailing sections ("Bagatelle" then "Astuces")
    each start their own run: the first block of each one — the section
    heading — carries the canonical gap; the prose between them does not.
    """
    doc = Document()
    doc.add_paragraph("Crêpe à l'ancienne").style = doc.styles["Title"]
    doc.add_paragraph("Ingrédients")
    doc.add_paragraph("Farine", style="List Bullet")
    doc.add_paragraph("Préparation")
    doc.add_paragraph("Cuire.", style="List Number")
    first = doc.add_paragraph("Bagatelle", style="Heading 1")
    first.paragraph_format.space_before = DocxPt(0)
    doc.add_paragraph("On sert avec la sauce.")
    second = doc.add_paragraph("Astuces", style="Heading 1")
    second.paragraph_format.space_before = DocxPt(0)
    doc.add_paragraph("La pâte repose une heure.")

    recipe = _parse_with_config(tmp_path, doc, _notes_config("normalize"))
    assert _notes_block_by_text(recipe, "Bagatelle").space_before_pt == pytest.approx(12.0)
    assert _notes_block_by_text(recipe, "On sert avec la sauce.").space_before_pt is None
    assert _notes_block_by_text(recipe, "Astuces").space_before_pt == pytest.approx(12.0)
