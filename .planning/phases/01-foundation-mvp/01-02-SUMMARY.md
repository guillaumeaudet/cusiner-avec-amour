---
phase: 01
plan: 02
subsystem: ir
requirements-completed: [PARSE-01, PARSE-02, PARSE-03, PARSE-04, PARSE-05, PARSE-06, PARSE-07, VAL-01]
key-files-created:
  - src/docbuilder/ir/__init__.py
  - src/docbuilder/ir/models.py
  - src/docbuilder/ir/section_role.py
  - src/docbuilder/ir/parser.py
  - src/docbuilder/ir/images.py
  - tests/fixtures/build_fixtures.py
  - tests/fixtures/*.docx
  - tests/fixtures/shared_image.png
  - tests/snapshots/standard_recipe.json
  - tests/snapshots/hero_image_recipe.json
  - tests/unit/test_section_role.py
  - tests/unit/test_parser.py
  - tests/unit/test_images.py
  - tests/unit/test_tables_degrade.py
  - tests/unit/test_image_dedup.py
  - tests/unit/test_validate_command.py
  - tests/conftest.py
key-decisions:
  - "IR is pure data: Recipe/Block/TextRun/Image are Pydantic models with stable JSON round-trips."
  - "Section role inference uses accent-fold + documented synonym lists; style-name aliases + outline level fallback."
  - "Images are extracted via OOXML walk over w:drawing/a:blip, deduplicated by SHA-256, stored in images_dir."
  - "Tables degrade to one body Block per cell; exactly one INFO log per recipe."
  - "docbuilder validate prints pretty JSON via rich.print_json and exits 0/1."
duration: 20 min
completed: 2026-07-19
---

# Phase 01 Plan 02: Parse + IR + Images — Summary

## Accomplishments

1. **Pydantic v2 IR** — `Recipe`, `Block`, `TextRun`, `Image`, `StyleHint`, and `Role` Literal. `Recipe.blocks_for(role)` accessor returns an empty list for absent roles.
2. **Section-role inference** — `infer_role(text, style_name, outline_level)` implements accent-folding, documented synonym lists for ingredients/steps/notes, French style aliases (`Titre` → title, `Titre 1` → heading_1), and outline-level fallback.
3. **OOXML image extraction** — `extract_images` walks `w:drawing`/`a:blip`, reads `r:embed`, writes SHA-256-deduplicated files to `images_dir`, preserves EMU dimensions, and records content type + alt text.
4. **Parser** — `parse_recipe(stub, images_dir)` produces a `Recipe` from `.docx`. Title resolution prefers title/heading_1, falls back to first non-empty paragraph. List items inherit the current section role (ingredients/steps/notes). Tables degrade to body text blocks with one INFO log per recipe.
5. **Golden fixtures** — `tests/fixtures/build_fixtures.py` generates 9 deterministic `.docx` fixtures + `shared_image.png`. `conftest.py` auto-regenerates them if missing and provides `--update-snapshots`.
6. **Snapshot tests** — `standard_recipe.json` and `hero_image_recipe.json` ground the parser contract.
7. **Live `validate` command** — `docbuilder validate <docx>` prints the IR as pretty JSON via Rich; exits 0 on success, 1 on parse failure, and uses Typer's `exists=True` for invalid paths.

## Verification

- `uv run python tests/fixtures/build_fixtures.py` exits 0 and all fixtures exist with non-zero size.
- `uv run pytest tests/unit/test_section_role.py tests/unit/test_parser.py tests/unit/test_images.py tests/unit/test_image_dedup.py tests/unit/test_tables_degrade.py tests/unit/test_validate_command.py -v` passes 27 tests.
- `uv run docbuilder validate tests/fixtures/standard_recipe.docx` exits 0 and prints JSON containing `recipe_id`, `blocks`, and `images`.
- `Recipe.model_dump_json` round-trip is stable.

## Deviations from Plan

- **Active section role propagation**: Added so that list items under `Ingrédients`/`Préparation` headings receive the correct `ingredients`/`steps` role. The plan's per-paragraph `infer_role` alone would mark them as `body`. This is a parser enhancement, not a behavioral change, and is covered by the `standard_recipe` fixture test.
- **Fixture count**: The plan frontmatter lists 9 `.docx` files; the body occasionally says 8. We generated all 9 described fixtures.
- **List detection**: Expanded beyond `numPr` to also detect `List Bullet` / `List Number` style names, which python-docx applies to list paragraphs created via `add_paragraph(..., style="List Bullet")`.

## Next Up

Ready for **01-03: Templates + Dual Render**.
