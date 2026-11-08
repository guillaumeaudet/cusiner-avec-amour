"""Unit tests for overflow page planning in the simple layout."""

from pathlib import Path

from docbuilder.ir.models import Block, Recipe, TextRun
from docbuilder.render.simple_pages import (
    block_height_in,
    plan_simple_pages,
)
from docbuilder.templates.manifest import Margins

_PAGE = (8.5, 11.0)


def _recipe(blocks: list[Block], page_hint: int | None = None) -> Recipe:
    return Recipe(
        recipe_id="r",
        source_path=Path("/tmp/r.docx"),
        title="Ma recette",
        blocks=blocks,
        page_hint=page_hint,
    )


def _long_steps(n: int, role_text: str = "Préparation") -> list[Block]:
    """A source-typical steps section: heading + n couplet-length steps."""
    return [
        Block(role="steps", kind="text", text=role_text),
        *(
            Block(
                role="steps",
                kind="list",
                text=f"Étape {i} : mélanger la pâte avec soin puis laisser reposer "
                "au froid une heure avant d'abaisser finement Rainbowbillow",
                is_ordered_list=True,
            )
            for i in range(1, n + 1)
        ),
    ]


def _page_blocks(plan) -> list[list[Block]]:
    """Every planned page as its block list (page 1 flattened)."""
    from itertools import chain

    first_blocks = list(
        chain(
            plan.first.header_blocks,
            [plan.first.image_block] if plan.first.image_block else [],
            *(heading_items for heading_items in plan.first.ingredient_groups),
            plan.first.steps_blocks,
            plan.first.notes_blocks,
        )
    )
    return [first_blocks] + [c.blocks for c in plan.continuations]


def test_recipe_without_ingredients_starts_steps_at_header_zone() -> None:
    """A recipe with no ingredients section never reserves an empty
    ingredient region: for a split plan, page-1 steps fit right below
    the header zone, not below a legacy reserved gap."""
    blocks = [
        Block(role="title", kind="text", text="Fromage maison"),
        Block(role="steps", kind="text", text="Préparation"),
        *(
            Block(
                role="steps",
                kind="list",
                text=f"Étape {i} : brasser le lait dans le chaudron puis laisser "
                "reposer au froid une heure avant d'égoutter dans un cotonbillis",
                is_ordered_list=True,
            )
            for i in range(1, 13)
        ),
    ]
    plan = plan_simple_pages(_recipe(blocks), margins=Margins(), page_size=_PAGE, split="auto")
    assert plan.first.ingredient_groups == []
    # The steps flow on page 1 is what fits below the header zone — no
    # 2.6in reserved gap shortening page 1's budget.
    assert plan.first.steps_blocks
    assert len(plan.first.steps_blocks) > 2


def test_short_recipe_is_single_page() -> None:
    blocks = [
        Block(role="title", kind="text", text="Tarte"),
        Block(role="ingredients", kind="text", text="Ingrédients"),
        Block(role="ingredients", kind="list", text="Pommes"),
        Block(role="steps", kind="text", text="Préparation"),
        Block(role="steps", kind="list", text="Cuire 30 minutes.", is_ordered_list=True),
        Block(role="notes", kind="text", text="Se congèle bien."),
    ]
    plan = plan_simple_pages(_recipe(blocks), margins=Margins(), page_size=_PAGE)
    assert plan.page_count == 1
    assert plan.continuations == []
    # Everything renders on page 1 exactly as the single-page layout did.
    assert [b.text for b in plan.first.steps_blocks] == ["Préparation", "Cuire 30 minutes."]
    assert [b.text for b in plan.first.notes_blocks] == ["Se congèle bien."]


def test_unmarked_long_recipe_stays_single_page() -> None:
    """Without an "(N pages)" marker, length alone never splits a recipe."""
    steps = _long_steps(40)
    plan = plan_simple_pages(_recipe(steps), margins=Margins(), page_size=_PAGE)
    assert plan.page_count == 1
    # The single-page layout still carries everything (shrink-to-fit).
    assert [b.text for b in plan.first.steps_blocks] == [b.text for b in steps]
    assert plan.first.notes_blocks == []


def test_marked_long_recipe_splits_across_pages() -> None:
    steps = _long_steps(40)
    plan = plan_simple_pages(_recipe(steps, page_hint=2), margins=Margins(), page_size=_PAGE)
    assert plan.page_count >= 2

    # Conservation: every steps block lands somewhere, once.
    planned = [b for page in _page_blocks(plan) for b in page if b.kind == "list"]
    assert [b.text for b in planned] == [b.text for b in steps[1:]]

    # Page 1 keeps the steps heading and some steps.
    assert plan.first.steps_blocks[0].text == "Préparation"
    assert len(plan.first.steps_blocks) > 1
    # Continuation pages carry "(suite)" flows.
    assert plan.continuations[0].blocks[0].kind == "list"


def test_split_never_breaks_mid_block() -> None:
    steps = _long_steps(25)
    plan = plan_simple_pages(_recipe(steps, page_hint=2), margins=Margins(), page_size=_PAGE)
    for a, b in zip(plan.continuations, plan.continuations[1:]):
        assert a.blocks[-1] is not b.blocks[0]
    # Every continuation block is a distinct object, not shared.
    ids = [id(b) for c in plan.continuations for b in c.blocks]
    assert len(ids) == len(set(ids))


def test_steps_numbering_continues_across_pages() -> None:
    steps = _long_steps(40)
    plan = plan_simple_pages(_recipe(steps, page_hint=2), margins=Margins(), page_size=_PAGE)
    ordered_before = sum(
        1 for b in plan.first.steps_blocks if b.kind == "list" and b.is_ordered_list
    )
    for continuation in plan.continuations:
        assert continuation.ordered_start == ordered_before
        ordered_before += sum(
            1 for b in continuation.blocks if b.kind == "list" and b.is_ordered_list
        )


def test_page_hint_forces_second_page() -> None:
    """A "(2 pages)" recipe splits even when the estimate says it fits."""
    steps = _long_steps(3)
    plan = plan_simple_pages(_recipe(steps, page_hint=2), margins=Margins(), page_size=_PAGE)
    assert plan.page_count == 2
    assert plan.first.steps_blocks[0].text == "Préparation"
    assert [b.text for b in plan.first.steps_blocks if b.kind == "list"] == [
        b.text for b in steps[1:3]
    ]
    assert [b.text for b in plan.continuations[0].blocks] == [steps[3].text]


def test_page_hint_never_reduces_estimator_pages() -> None:
    """The estimate wins when it already packs more pages than the marker."""
    steps = _long_steps(40)
    plan = plan_simple_pages(_recipe(steps, page_hint=2), margins=Margins(), page_size=_PAGE)
    assert plan.page_count > 2


def test_source_geometry_drives_page_turns() -> None:
    """A marked recipe packs like the original print (Letter, 1in margins)."""
    from docbuilder.ir.models import SourcePage

    steps = _long_steps(6)
    recipe = _recipe(steps, page_hint=2)
    recipe = recipe.model_copy(
        update={
            "source_page": SourcePage(
                page_w_in=8.5,
                page_h_in=11.0,
                top_in=1.0,
                bottom_in=1.0,
                left_in=1.0,
                right_in=1.0,
            )
        }
    )
    plan = plan_simple_pages(recipe, margins=Margins(), page_size=_PAGE)
    # Source usable height is 9in vs the slide's 9.5in content box... (both
    # wide enough here): the short flow stays on one faithful page layout is
    # not forced — packing may still fit on a single page.
    assert plan.page_count >= 1
    # Every step lands exactly once, in order.
    planned = [b for page in _page_blocks(plan) for b in page if b.kind == "list"]
    assert [b.text for b in planned] == [b.text for b in steps[1:]]


def test_source_geometry_moves_group_whole_with_heading() -> None:
    """A group over the original page's remaining space moves there whole."""
    from docbuilder.ir.models import SourcePage

    big_items = [
        Block(role="ingredients", kind="list", text="Ingrédient long " * 8) for _ in range(1, 13)
    ]
    blocks = [
        Block(role="ingredients", kind="text", text="Ingrédients"),
        *big_items,
        Block(role="steps", kind="text", text="Préparation"),
        Block(role="steps", kind="list", text="Cuire.", is_ordered_list=True),
    ]
    recipe = _recipe(blocks, page_hint=2).model_copy(
        update={
            # Usable height barely fits the header: the group cannot fit
            # page 1 of the original print.
            "source_page": SourcePage(
                page_w_in=8.5,
                page_h_in=11.0,
                top_in=3.0,
                bottom_in=4.0,
                left_in=1.0,
                right_in=1.0,
            )
        }
    )
    plan = plan_simple_pages(recipe, margins=Margins(), page_size=_PAGE)
    assert plan.page_count >= 2
    # Page 1 carries no ingredient group; the moved group keeps its
    # heading "Ingrédients" with its items, and the steps section follows
    # on a later continuation page (the group alone overfills this page).
    assert plan.first.ingredient_groups == []
    moved_page = plan.continuations[0].blocks
    assert moved_page[0].text == "Ingrédients"
    last_page = plan.continuations[-1].blocks
    assert "Cuire." in [b.text for b in last_page]


def test_source_geometry_with_moved_group_keeps_steps_after() -> None:
    """When a group moves, the steps section moves with it (source order)."""
    from docbuilder.ir.models import SourcePage

    big_items = [
        Block(role="ingredients", kind="list", text="Ingrédient long " * 8) for _ in range(1, 13)
    ]
    blocks = [
        Block(role="ingredients", kind="text", text="Ingrédients"),
        *big_items,
        Block(role="steps", kind="text", text="Préparation"),
        *[
            Block(role="steps", kind="list", text=f"Étape {i} : cuire.", is_ordered_list=True)
            for i in range(1, 4)
        ],
    ]
    recipe = _recipe(blocks, page_hint=2).model_copy(
        update={
            "source_page": SourcePage(
                page_w_in=8.5,
                page_h_in=11.0,
                top_in=3.0,
                bottom_in=4.0,
                left_in=1.0,
                right_in=1.0,
            )
        }
    )
    plan = plan_simple_pages(recipe, margins=Margins(), page_size=_PAGE)
    # Steps land AFTER the moved group: a fresh group-only page comes
    # first, then the steps heading travels with its flow.
    steps_plan = next(
        c for c in plan.continuations if any(b.text.startswith("Étape") for b in c.blocks)
    )
    group_plan = next(
        c for c in plan.continuations if any(b.text == "Ingrédients" for b in c.blocks)
    )
    assert plan.continuations.index(group_plan) < plan.continuations.index(steps_plan)
    steps_page = steps_plan.blocks
    assert [b.text for b in steps_page][:1] == ["Préparation"]
    step_positions = [i for i, b in enumerate(steps_page) if b.text.startswith("Étape")]
    assert step_positions == list(range(1, 4))


def test_split_off_stays_single_page() -> None:
    """``split = "off"`` ignores the marker entirely."""
    steps = _long_steps(40)
    plan = plan_simple_pages(
        _recipe(steps, page_hint=2), margins=Margins(), page_size=_PAGE, split="off"
    )
    assert plan.page_count == 1
    assert len(plan.first.steps_blocks) == 41


def test_overflowing_ingredient_group_moves_whole() -> None:
    """A group too tall for page 1 moves to a continuation page intact."""
    big_items = [
        Block(
            role="ingredients",
            kind="list",
            text=f"Ingrédient long {i} " + "de la préparation de la salade " * 6,
        )
        for i in range(1, 25)
    ]
    blocks = [
        Block(role="ingredients", kind="text", text="Ingrédients"),
        *big_items,
        Block(role="steps", kind="text", text="Préparation"),
        Block(role="steps", kind="list", text="Cuire.", is_ordered_list=True),
    ]
    plan = plan_simple_pages(_recipe(blocks, page_hint=3), margins=Margins(), page_size=_PAGE)
    assert plan.page_count >= 2
    # The heading and every item of the overflowing group travel together
    # to one continuation page, then the steps section follows on the last.
    plan_pages = _page_blocks(plan)
    group_page = next(page for page in plan_pages if any(b.text == "Ingrédients" for b in page))
    assert [b.text for b in group_page if b.kind == "list"] == [b.text for b in big_items]


def test_block_height_estimation_is_monotone() -> None:
    short = Block(kind="text", text="court")
    long_block = Block(kind="text", text="x" * 400)
    assert block_height_in(short, 3.0) < block_height_in(long_block, 3.0)
    # Wider column → fewer lines → smaller height.
    assert block_height_in(long_block, 3.0) > block_height_in(long_block, 7.0)
    # Larger source font → fewer characters fit a line → taller.
    larger = long_block.model_copy(update={"runs": [TextRun(text="x" * 400, font_size_pt=22.0)]})
    assert block_height_in(larger, 3.0) > block_height_in(long_block, 3.0)


def test_empty_body_stays_single_page() -> None:
    blocks = [Block(role="title", kind="text", text="Tarte")]
    plan = plan_simple_pages(_recipe(blocks, page_hint=2), margins=Margins(), page_size=_PAGE)
    assert plan.page_count == 1


def _letter_recipe(blocks: list[Block]) -> Recipe:
    """A marked recipe whose source page is Letter with 1in margins."""
    from docbuilder.ir.models import SourcePage

    return _recipe(blocks, page_hint=2).model_copy(
        update={
            "source_page": SourcePage(
                page_w_in=8.5,
                page_h_in=11.0,
                top_in=1.0,
                bottom_in=1.0,
                left_in=1.0,
                right_in=1.0,
            )
        }
    )


def test_explicit_page_break_forces_the_original_turn() -> None:
    """A Word page break after the ingredients puts all steps on page 2.

    This is the "Sauce spaghetti Enfant" shape: ingredients in the source's
    two-column section, then an explicit break before "Préparation"."""
    items = [Block(role="ingredients", kind="list", text=f"item {i}") for i in range(1, 28)]
    blocks = [
        Block(role="title", kind="text", text="Sauce spaghetti"),
        Block(role="ingredients", kind="text", text="Ingrédients"),
        *items,
        Block(role="steps", kind="text", text="Préparation", page_break_before=True),
        *[
            Block(role="steps", kind="list", text=f"Étape {i}.", is_ordered_list=True)
            for i in range(1, 7)
        ],
    ]
    plan = plan_simple_pages(_letter_recipe(blocks), margins=Margins(), page_size=_PAGE)
    assert plan.page_count == 2
    # Page 1: title + the whole ingredient group; no steps section there.
    assert plan.first.ingredient_groups
    assert [b.text for b in plan.first.ingredient_groups[0][1]] == [b.text for b in items]
    assert plan.first.steps_blocks == []
    # Page 2: the steps heading and every step.
    cont = plan.continuations[0].blocks
    assert cont[0].text == "Préparation"
    assert [b.text for b in cont[1:]] == [f"Étape {i}." for i in range(1, 7)]
    assert plan.continuations[0].ordered_start == 0


def _multi_line_text(label: str, lines: int) -> str:
    """Text whose estimator height is exactly ``lines`` body lines.

    The text-flow model measures ~61.4 chars per 11pt line on a 6.5in
    column (``simple_pages`` calibration), so ``lines * 61`` chars lands
    inside the ``lines``-line window.
    """
    text = label
    filler = "Étape de la marinade du grand livre à la maisonnée "
    while len(text) < 61 * lines:
        text += filler
    return text[: 61 * lines]


def test_page_turn_moves_trailing_subheading_to_its_content() -> None:
    """A sub-heading squeezed onto page 1's tail moves to its content.

    "Porc à la vietnamienne" shape: the "En accompagnement" sub-heading
    just fits the estimated page-1 budget, but the original print starts
    page 2 with it. Its content ("Salade de vermicelles" + steps) lives
    on the continuation page, so the sub-heading travels there and page 1
    ends on a step, exactly as Word paginated the source.
    """
    steps = [
        Block(
            role="steps",
            kind="list",
            text=_multi_line_text(f"Étape {i} : ", 10),
            is_ordered_list=True,
        )
        for i in (1, 2)
    ] + [
        Block(
            role="steps", kind="list", text=_multi_line_text("Étape 3 : ", 11), is_ordered_list=True
        ),
        Block(role="steps", kind="text", text="En accompagnement"),
        Block(role="steps", kind="text", text="Salade de vermicelles"),
        *(
            Block(role="steps", kind="list", text=f"Étape suite {i}.", is_ordered_list=True)
            for i in range(1, 7)
        ),
    ]
    blocks = [
        Block(role="title", kind="text", text="Porc à la vietnamienne"),
        Block(role="ingredients", kind="text", text="Ingrédients"),
        Block(role="ingredients", kind="list", text="Sucre"),
        Block(role="steps", kind="text", text="Préparation"),
        *steps,
    ]
    plan = plan_simple_pages(_letter_recipe(blocks), margins=Margins(), page_size=_PAGE)
    # The source estimation admits the sub-heading to page 1 and stops the
    # steps flow before "Salade de vermicelles" (both headings ride the
    # boundary window); the orphan rule then relocates the sub-heading.
    assert plan.page_count == 2
    # Page 1 ends on a step: no bare heading left at the bottom.
    assert plan.first.steps_blocks[0].text == "Préparation"
    assert plan.first.steps_blocks[-1].kind == "list"
    # The relocated sub-heading opens page 2, above its content.
    continuation = plan.continuations[0].blocks
    assert [b.text for b in continuation[:2]] == ["En accompagnement", "Salade de vermicelles"]
    assert continuation[2].text == "Étape suite 1."
    assert continuation[-1].text == "Étape suite 6."
    # Numbering across the turn keeps counting from page 1's steps.
    assert plan.continuations[0].ordered_start == 3
    # Every block lands once, in order.
    assert [b.text for b in continuation] == [
        "En accompagnement",
        "Salade de vermicelles",
        *(f"Étape suite {i}." for i in range(1, 7)),
    ]


def test_page_break_mid_steps_splits_the_flow() -> None:
    """A break between two step blocks ends the page exactly there."""
    steps = [
        Block(role="steps", kind="list", text=f"Étape {i}.", is_ordered_list=True)
        for i in range(1, 7)
    ]
    steps[2].page_break_before = True
    blocks = [
        Block(role="steps", kind="text", text="Préparation"),
        *steps,
    ]
    plan = plan_simple_pages(_letter_recipe(blocks), margins=Margins(), page_size=_PAGE)
    # Every step lands exactly once, in order.
    planned = [b for page in _page_blocks(plan) for b in page if b.kind == "list"]
    assert [b.text for b in planned] == [b.text for b in steps]
    # Page 1: heading + the steps before the break; the break pushes the
    # remaining steps to a fresh continuation page (numbering continues).
    assert [b.text for b in plan.first.steps_blocks] == ["Préparation", "Étape 1.", "Étape 2."]
    assert [b.text for b in plan.continuations[0].blocks] == [f"Étape {i}." for i in range(3, 7)]
    assert plan.continuations[0].ordered_start == 2


def test_split_carries_the_count_and_ref_of_the_running_list() -> None:
    """A "(2 pages)" split carries (count, ref) — not just a number.

    Steps 1–2 belong to source list abs:1, step 3 to list abs:2: page 2
    must learn both how many steps ran before the break and which list
    was running, so its flow can restart when the refs differ.
    """
    steps = [
        Block(role="steps", kind="text", text="Préparation"),
        *(
            Block(
                role="steps",
                kind="list",
                text=f"Couper les légumes en morceaux réguliers puis étape {i} "
                "au chaudron avant le service final dans Rainbowbillow",
                is_ordered_list=True,
                numbering_ref="abs:1" if i <= 2 else "abs:2",
            )
            for i in range(1, 4)
        ),
    ]
    plan = plan_simple_pages(_recipe(steps, page_hint=2), margins=Margins(), page_size=_PAGE)
    cont = plan.continuations[0]
    assert cont.ordered_start == 2
    assert cont.ordered_start_ref == "abs:1"
