"""Configuration model and loader for DocBuilder."""

import tomllib
import unicodedata
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

StyleRole = Literal[
    "title",
    "section_heading",
    "divider_chapter",
    "divider_section",
    "body",
    "ingredients",
    "steps",
    "notes",
]


def normalize_hex_color(value: str) -> str:
    """Normalize a hex color string to ``#rrggbb`` (lowercase).

    Accepts an optional leading ``#`` and 3-digit shorthand. Raises
    ``ValueError`` for anything that is not a valid hex color.
    """
    hex_part = value.strip().lstrip("#").lower()
    if len(hex_part) == 3:
        hex_part = "".join(c * 2 for c in hex_part)
    if len(hex_part) != 6 or any(c not in "0123456789abcdef" for c in hex_part):
        raise ValueError(f"Invalid hex color: {value!r} (expected #RRGGBB)")
    return f"#{hex_part}"


class ConfigError(Exception):
    """Raised when the configuration file cannot be loaded or validated."""

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.field = field


class SourceConfig(BaseModel):
    root: Path
    # Optional INDEX .docx that drives section structure and recipe order.
    # When set, the folder hierarchy is ignored; recipes listed in the index
    # are included (in index order) and everything else is skipped.
    index: Path | None = None
    # Front-matter .docx files rendered before the TOC (title page, dedication
    # preface...), in book order. Each file gets its own page followed by a
    # blank verso for duplex printing.
    front_matter: list[Path] = []
    # End-matter .docx files rendered after the last section (acknowledgements
    # ...), in book order. Same page + blank-verso treatment as front matter.
    end_matter: list[Path] = []


class OutputConfig(BaseModel):
    dir: Path = Path(".build/book")
    page_width_in: float = 8.5
    page_height_in: float = 11


# Canonical gap inserted above a recipe's trailing prose section
# ("Bagatelle", "Astuces", "Trucs & astuces") — one blank line, the same
# height the header chrome uses between its own sections.
NOTES_SECTION_GAP_PT = 12.0


class ItemSpacingConfig(BaseModel):
    """Canonical list-item spacing (the values normalization applies).

    The corpus's uniform look ("Fèves au lard") is the default: 0pt gaps
    between items at 1.15 line spacing. Both values are customizable per
    role via ``[templates.ingredient_spacing]`` / ``[templates.steps_spacing]``.
    """

    # Vertical gap between consecutive items, in points (carried on each
    # item's space-after; the next item's space-before stays 0). The run's
    # first item keeps its source space-before instead — that gap belongs
    # to the section heading above, not to the list rhythm.
    gap_pt: float = Field(default=0.0, ge=0)
    # Line-height multiplier applied to every item ("1.15" = Word's 1.15
    # lines; the docDefaults the corpus documents carry).
    line_spacing: float = Field(default=1.15, gt=0)


class TemplatesConfig(BaseModel):
    """Template assignment rules.

    TOML keys are stored NFC-normalized; quote non-ASCII keys in the TOML file.
    """

    default: str = "simple"
    folders: dict[str, str] = {}
    recipes: dict[str, str] = {}
    user_dir: Path | None = None
    # Recipe overflow policy: "auto" splits recipes whose content exceeds one
    # page onto "(suite)" continuation slides/pages; "off" keeps one recipe
    # on one page (text shrinks to fit at open time in PowerPoint).
    split: Literal["auto", "off"] = "auto"
    # Recipes whose free-text header note (anecdote) renders as a full-width
    # band directly below the header content (title column / hero image)
    # instead of inside the narrow header column beside the image (simple
    # layout, PPTX). The HTML preview always flows the note full width.
    note_full_width: dict[str, bool] = {}
    # Title spacing normalization. "off" keeps each source .docx's own title
    # paragraph spacing (faithful rendering); "all" normalizes every recipe's
    # title to the corpus Title-style spacing (5pt before, single line
    # spacing); "allowlist" normalizes only recipes listed in
    # ``title_spacing_recipes`` (matched against the recipe_id, i.e. the
    # file stem — same key style as ``templates.recipes``).
    title_spacing: Literal["off", "all", "allowlist"] = "off"
    title_spacing_recipes: list[str] = []
    # List-item spacing normalization for the ingredient and numbered steps
    # lists. Source .docx files mix paragraphs that explicitly zero their
    # spacing with siblings that inherit the document default (6pt before),
    # so the vertical gaps inside one list vary item to item. Each key is
    # either:
    #   "normalize" — the corpus's uniform look (0pt gaps, 1.15 line
    #                 spacing, e.g. "Fèves au lard") — the default;
    #   "off"       — keep each source's own spacing (faithful rendering);
    #   a table     — custom canonical values, e.g.
    #                 ingredient_spacing = { gap_pt = 3.0, line_spacing = 1.3 }
    #                 (a bare number is shorthand for line_spacing only).
    # The first item's space-before is always kept faithful, so the gap
    # below the section heading stays whatever the source carries.
    ingredient_spacing: Literal["off", "normalize"] | ItemSpacingConfig = "normalize"
    steps_spacing: Literal["off", "normalize"] | ItemSpacingConfig = "normalize"
    # Section spacing for the trailing prose section that follows the
    # preparation steps ("Bagatelle", "Astuces", "Trucs & astuces" — the
    # parser routes those unrecognized Heading-styled sections into the
    # ``notes`` role). The source .docx usually leaves them nearly touching
    # the last step, so the canonical look inserts a gap above each such
    # section (page 1, "(suite)" continuation pages, sub-recipe units;
    # honored by the PPTX spacing and the HTML margin alike). Keys:
    #   "normalize" — the corpus default gap (``NOTES_SECTION_GAP_PT``),
    #                 12pt — the default;
    #   "off"       — keep each source's own spacing (faithful rendering);
    #   a table     — a custom gap, e.g. notes_spacing = { gap_pt = 18.0 }
    #                 (a bare number is shorthand for gap_pt only — prose
    #                 keeps its source line spacing, so ``line_spacing``
    #                 is not honored here).
    notes_spacing: Literal["off", "normalize"] | ItemSpacingConfig = "normalize"

    @field_validator("ingredient_spacing", "steps_spacing", mode="before")
    @classmethod
    def _coerce_item_spacing(cls, value: object) -> object:
        """Accept a bare number as {line_spacing = n} shorthand."""
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return value
        return {"line_spacing": float(value)}

    @field_validator("notes_spacing", mode="before")
    @classmethod
    def _coerce_notes_spacing(cls, value: object) -> object:
        """Accept a bare number as {gap_pt = n} shorthand for the notes gap."""
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return value
        return {"gap_pt": float(value)}

    # Per-recipe original page-turn overrides. When the printed original's
    # pagination is not reproducible from the synced .docx (a later
    # Word/Docs edit re-flowed its section breaks), give the number of
    # preparation steps the original's page 1 carries. The split planner
    # pins the split there: page 1 = header stack + hero image + every
    # ingredient group + the steps heading + those first N steps; the
    # remaining steps flow onto the completion page(s) with their
    # numbering continuing. Keys are recipe_ids (file stems),
    # NFC-normalized.
    split_overrides: dict[str, int] = {}
    # Per-recipe sub-recipe split ("Sauce pour fondue": one .docx holding
    # several sub-recipes, each with its own Ingrédients/Préparation).
    # Value = how many sub-recipe units the printed original's page 1
    # carries; the rest moves whole to the continuation page(s) in source
    # order. Takes precedence over ``split_overrides`` for the same
    # recipe. Keys are recipe_ids (file stems), NFC-normalized.
    subrecipe_split: dict[str, int] = {}

    @field_validator(
        "folders", "recipes", "note_full_width", "split_overrides", "subrecipe_split", mode="before"
    )
    @classmethod
    def _normalize_keys(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        return {unicodedata.normalize("NFC", k): v for k, v in value.items()}

    @field_validator("split_overrides", "subrecipe_split", mode="before")
    @classmethod
    def _coerce_split_overrides(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        coerced: dict[str, int] = {}
        for key, entry in value.items():
            try:
                count = int(entry)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"split_overrides[{key!r}] must be a step count, got {entry!r}"
                ) from exc
            if count < 1:
                raise ValueError(
                    f"split_overrides[{key!r}] must be >= 1 (steps on original page 1)"
                )
            coerced[key] = count
        return coerced

    @field_validator("subrecipe_split", mode="before")
    @classmethod
    def _coerce_subrecipe_split(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        coerced: dict[str, int] = {}
        for key, entry in value.items():
            try:
                count = int(entry)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"subrecipe_split[{key!r}] must be a unit count, got {entry!r}"
                ) from exc
            if count < 1:
                raise ValueError(
                    f"subrecipe_split[{key!r}] must be >= 1 (units on original page 1)"
                )
            coerced[key] = count
        return coerced

    @field_validator("title_spacing_recipes", mode="before")
    @classmethod
    def _normalize_recipe_ids(cls, value: object) -> object:
        if not isinstance(value, list):
            return value
        return [unicodedata.normalize("NFC", item) for item in value]


def resolve_item_spacing(
    value: Literal["off", "normalize"] | ItemSpacingConfig | float,
) -> ItemSpacingConfig | None:
    """Resolve a list-item spacing key to its canonical values.

    ``"off"`` → ``None`` (keep each source's own spacing); ``"normalize"``
    → the corpus default (``ItemSpacingConfig()``); a table → the custom
    values it carries; a bare number → the corpus default with that line
    spacing (the TOML shorthand, honored here too so direct attribute
    assignment behaves like the loaded config).
    """
    if value == "off":
        return None
    if isinstance(value, bool):
        return ItemSpacingConfig()
    if isinstance(value, (int, float)):
        return ItemSpacingConfig(line_spacing=float(value))
    if isinstance(value, ItemSpacingConfig):
        return value
    return ItemSpacingConfig()


def resolve_notes_spacing(
    value: Literal["off", "normalize"] | ItemSpacingConfig | float,
) -> ItemSpacingConfig | None:
    """Resolve the trailing-notes section spacing key to its canonical gap.

    ``"off"`` → ``None`` (keep each source's own spacing); ``"normalize"``
    → the corpus default (``NOTES_SECTION_GAP_PT``); a table → the custom
    values it carries (only ``gap_pt`` is honored — notes are prose and
    keep their source line spacing); a bare number → the corpus default
    with that gap (the TOML shorthand, honored here too so direct
    attribute assignment behaves like the loaded config).
    """
    if value == "off":
        return None
    if isinstance(value, bool):
        return ItemSpacingConfig(gap_pt=NOTES_SECTION_GAP_PT)
    if isinstance(value, (int, float)):
        return ItemSpacingConfig(gap_pt=float(value))
    if isinstance(value, ItemSpacingConfig):
        return value
    return ItemSpacingConfig(gap_pt=NOTES_SECTION_GAP_PT)


class TocConfig(BaseModel):
    order: list[str] = [
        "Plats principaux",
        "Entrées",
        "Desserts",
        "Salades",
        "Soupes",
        "Légumes et condiments",
        "Déjeuners et collations",
        "Bonus",
    ]
    # Index mode only: font-family overrides for the TOC's own chrome lines.
    # ``doc_title_font`` targets the document-title line(s) — "INDEX DES
    # RECETTES" — poured full-width above the columns, and wins over
    # ``title_font`` when both are set (title lines are the only kind
    # "title" carries, so the two keys overlap by design; ``title_font``
    # remains for flows whose header is not the document title).
    # ``section_font`` targets the section headings (kind "section").
    # ``None`` keeps the source document's font (after ``[font_remap]``).
    # Entry rows, blanks and "other" lines always keep their source fonts.
    doc_title_font: str | None = None
    title_font: str | None = None
    section_font: str | None = None
    # Index mode only: re-flow the INDEX .docx into two full-height columns
    # per slide. Compact: the source's blank spacers and its manual page
    # breaks are dropped (they encode the document's own pagination), the
    # indent geometry narrows to the column width, and slides break where a
    # column fills — not where the document's pages did. See
    # docbuilder.render.toc_index.
    two_column: bool = False
    # Index mode's two-column compact pages only: section headings whose
    # name matches (case-insensitively) start a fresh TOC page — the deck's
    # pages then follow the book's own chapter groupings instead of pure
    # column-fill. Section names are the source document's heading text
    # ("Plats principaux", "Desserts", "Bonus", ...).
    break_before: list[str] = []


class StyleToken(BaseModel):
    """A single typography token for a structural role."""

    font_family: str | None = None
    size_pt: float | None = None
    color: str | None = None
    bold: bool | None = None
    italic: bool | None = None


class DividerRuleConfig(BaseModel):
    """Horizontal rule drawn between the chapter line and the section name
    on section dividers (only when the divider has a chapter line).

    Absent from the config = no rule is drawn.
    """

    color: str = "#F75D5D"
    # Line weight in points.
    thickness_pt: float = 1.0
    # Rule length as a percentage of the content-box width, centered.
    width_pct: float = 40.0
    # Vertical breathing room: gap under the chapter line and above the
    # section name.
    space_above_pt: float = 8.0
    space_below_pt: float = 8.0

    @field_validator("color", mode="before")
    @classmethod
    def _normalize_color(cls, value: object) -> object:
        if isinstance(value, str):
            return normalize_hex_color(value)
        return value


class StyleConfig(BaseModel):
    """Global typography configuration for all structural roles."""

    title: StyleToken = StyleToken()
    section_heading: StyleToken = StyleToken()
    divider_chapter: StyleToken = StyleToken()
    divider_section: StyleToken = StyleToken()
    body: StyleToken = StyleToken()
    ingredients: StyleToken = StyleToken()
    steps: StyleToken = StyleToken()
    notes: StyleToken = StyleToken()
    # Optional horizontal rule between the chapter line and the section
    # name on dividers; None (no [styles.divider_rule] table) = no rule.
    divider_rule: DividerRuleConfig | None = None


class EnhanceConfig(BaseModel):
    """Offline image enhancement: upscale images that print below threshold.

    Enabled explicitly; a build with enhancement never touches the network —
    the Real-ESRGAN binary + models are fetched once by ``make models``.
    """

    enabled: bool = False
    # Minimum acceptable effective dpi (native pixels ÷ placed inches).
    min_dpi: int = 300
    # Explicit binary path; default searches PATH then .cache/realesrgan/app/.
    binary: Path | None = None
    # Explicit models folder; default is ``models/`` next to the binary.
    models_dir: Path | None = None


class HtmlConfig(BaseModel):
    """HTML preview options.

    The printed book comes from the PPTX; these keys only shape the
    HTML preview.
    """

    # Book cover image (page 1 of the printed cover, exported once by
    # the user from the cover PDF), shown full-page as the preview's
    # home page. Unset → index.html keeps the TOC-list behavior.
    cover_image: Path | None = None


class Config(BaseModel):
    source: SourceConfig
    output: OutputConfig = OutputConfig()
    templates: TemplatesConfig = TemplatesConfig()
    toc: TocConfig = TocConfig()
    styles: StyleConfig = StyleConfig()
    template_overrides: dict[str, dict[StyleRole, StyleToken]] = Field(default_factory=dict)
    # Render-time find/replace on run colors, applied to the recipe-header
    # *provenance* lines ("RECETTE DE ...") and the TOC index entries: each
    # key (an old color) is replaced by its value (a new color). Titles,
    # body text, notes, and front matter/end matter are NOT remapped.
    color_remap: dict[str, str] = {}

    # Parse-time find/replace on run font names, applied to ALL recipe
    # content blocks and the TOC index entries: each key (a source font,
    # matched case-insensitively) is replaced by its value (the new font).
    # Applied in the IR so layout metrics budget the new face. Front
    # matter/end matter are NOT remapped; runs with no explicit font pass
    # through untouched.
    font_remap: dict[str, str] = {}

    # Section divider slides: mapping of section name → the chapter line
    # shown above it on the divider ("Plats principaux" over "Porc"). The
    # walkers infer the chapter from the source (INDEX: the most recent
    # heading with no direct entries; folders: the parent folder); an entry
    # here overrides the inference — "" removes the chapter line so the
    # section name shows alone. Keys are NFC-normalized and matched
    # case-insensitively against the section name; values stay verbatim.
    section_chapters: dict[str, str] = {}

    # Offline image enhancement (Real-ESRGAN). See docbuilder.enhance.
    enhance: EnhanceConfig = EnhanceConfig()

    # HTML preview options (cover home page). See docbuilder.config.HtmlConfig.
    html: HtmlConfig = HtmlConfig()

    @field_validator("color_remap", mode="before")
    @classmethod
    def _normalize_color_remap(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        normalized: dict[str, str] = {}
        for old, new in value.items():
            if not isinstance(old, str) or not isinstance(new, str):
                raise ValueError("color_remap keys and values must be hex color strings")
            key = normalize_hex_color(old)
            replacement = normalize_hex_color(new)
            normalized[key] = replacement
        return normalized

    @field_validator("font_remap", mode="before")
    @classmethod
    def _normalize_font_remap(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        normalized: dict[str, str] = {}
        for old, new in value.items():
            if not isinstance(old, str) or not isinstance(new, str):
                raise ValueError("font_remap keys and values must be font name strings")
            normalized[old.strip().lower()] = new.strip()
        return normalized

    @field_validator("section_chapters", mode="before")
    @classmethod
    def _normalize_section_chapters(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        normalized: dict[str, str] = {}
        for section, chapter in value.items():
            if not isinstance(section, str) or not isinstance(chapter, str):
                raise ValueError("section_chapters keys and values must be strings")
            key = unicodedata.normalize("NFC", section).strip().casefold()
            normalized[key] = chapter
        return normalized


def resolve_cover_image(config: Config) -> Path | None:
    """Return the configured cover image path for the HTML preview.

    Raises ``ConfigError`` when ``[html] cover_image`` is set but the
    file does not exist — the cover home page is opt-in, but once a
    path is configured, a broken path must fail the build (the CLI calls
    this right after config load, before parsing/enhancement; the HTML
    renderer calls it as its authoritative check). Returns ``None``
    when unset — the default build carries no cover home page.
    """
    cover = config.html.cover_image
    if cover is None:
        return None
    if not cover.is_file():
        raise ConfigError(
            f"Cover image not found: {cover} ([html] cover_image)",
            field="html.cover_image",
        )
    return cover


def load_docbuilder_toml(path: Path) -> Config:
    """Load and validate ``docbuilder.toml`` using stdlib ``tomllib``.

    Raises ``ConfigError`` when the file is missing, malformed, or invalid.
    """
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Invalid TOML in {path}: {exc}") from exc
    except FileNotFoundError as exc:
        raise ConfigError(f"Config file not found: {path}") from exc
    except OSError as exc:
        raise ConfigError(f"Could not read config file {path}: {exc}") from exc

    try:
        return Config.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"Config validation failed: {exc}") from exc
