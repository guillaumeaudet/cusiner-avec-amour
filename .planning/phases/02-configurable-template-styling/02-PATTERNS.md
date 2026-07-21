# Phase 2: Configurable Template Styling - Pattern Map

**Mapped:** 2026-07-21
**Files analyzed:** 20
**Analogs found:** 19 / 20

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `src/docbuilder/config.py` | config | transform | `src/docbuilder/config.py` (existing) | exact |
| `src/docbuilder/context.py` | context/provider | transform | `src/docbuilder/context.py` (existing) | exact |
| `src/docbuilder/render/style.py` | utility | transform | `src/docbuilder/render/faithful.py` | role-match |
| `src/docbuilder/render/html.py` | renderer | file-I/O | `src/docbuilder/render/html.py` (existing) | exact |
| `src/docbuilder/render/faithful.py` | utility | transform | `src/docbuilder/render/faithful.py` (existing) | exact |
| `src/docbuilder/templates/_builtins/simple/render_html.py` | component | file-I/O | `src/docbuilder/templates/_builtins/simple/render_html.py` (existing) | exact |
| `src/docbuilder/templates/_builtins/simple/render_pptx.py` | component | transform | `src/docbuilder/templates/_builtins/simple/render_pptx.py` (existing) | exact |
| `src/docbuilder/templates/_builtins/image-top/render_html.py` | component | file-I/O | `src/docbuilder/templates/_builtins/simple/render_html.py` | role-match |
| `src/docbuilder/templates/_builtins/image-top/render_pptx.py` | component | transform | `src/docbuilder/templates/_builtins/image-top/render_pptx.py` (existing) | exact |
| `src/docbuilder/templates/_builtins/image-left/render_html.py` | component | file-I/O | `src/docbuilder/templates/_builtins/simple/render_html.py` | role-match |
| `src/docbuilder/templates/_builtins/image-left/render_pptx.py` | component | transform | `src/docbuilder/templates/_builtins/image-left/render_pptx.py` (existing) | exact |
| `src/docbuilder/templates/_builtins/two-column/render_html.py` | component | file-I/O | `src/docbuilder/templates/_builtins/two-column/render_html.py` (existing) | exact |
| `src/docbuilder/templates/_builtins/two-column/render_pptx.py` | component | transform | `src/docbuilder/templates/_builtins/two-column/render_pptx.py` (existing) | exact |
| `src/docbuilder/templates/_builtins/cover/render_pptx.py` | component | transform | `src/docbuilder/templates/_builtins/cover/render_pptx.py` (existing) | exact |
| `src/docbuilder/templates/_builtins/cover/render_html.py` | component | file-I/O | `src/docbuilder/templates/_builtins/cover/render_html.py` (existing) | exact |
| `src/docbuilder/render/chrome/static/book.css` | config/asset | file-I/O | `src/docbuilder/render/chrome/static/book.css` (existing) | exact |
| `docbuilder.toml` | config | file-I/O | `docbuilder.toml` (existing) | exact |
| `tests/unit/test_config.py` | test | request-response | `tests/unit/test_config.py` (existing) | exact |
| `tests/unit/test_style.py` | test | request-response | `tests/unit/test_assign.py` | role-match |
| `src/docbuilder/render/pptx.py` | orchestrator | transform | `src/docbuilder/render/pptx.py` (existing) | exact |

## Pattern Assignments

### `src/docbuilder/config.py` (config, transform)

**Analog:** `src/docbuilder/config.py` (lines 1-86)

**Imports pattern** (lines 1-7):
```python
"""Configuration model and loader for DocBuilder."""

import unicodedata
from pathlib import Path

import tomllib
from pydantic import BaseModel, ValidationError, field_validator
```

**Nested Pydantic config pattern** (lines 19-65):
```python
class SourceConfig(BaseModel):
    root: Path


class OutputConfig(BaseModel):
    dir: Path = Path(".build/book")
    page_width_in: float = 8.5
    page_height_in: float = 11


class TemplatesConfig(BaseModel):
    """Template assignment rules.

    TOML keys are stored NFC-normalized; quote non-ASCII keys in the TOML file.
    """

    default: str = "simple"
    folders: dict[str, str] = {}
    recipes: dict[str, str] = {}
    user_dir: Path | None = None

    @field_validator("folders", "recipes", mode="before")
    @classmethod
    def _normalize_keys(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        return {unicodedata.normalize("NFC", k): v for k, v in value.items()}


class Config(BaseModel):
    source: SourceConfig
    output: OutputConfig = OutputConfig()
    templates: TemplatesConfig = TemplatesConfig()
    toc: TocConfig = TocConfig()
```

**Error handling / loader pattern** (lines 68-86):
```python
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
```

**Pattern to copy:** Add `StyleToken` and `StyleConfig` nested Pydantic models, and a `template_overrides: dict[str, dict[Role, StyleToken]]` field on `Config` using `Field(default_factory=dict)`. Use `Literal` for the `Role` token names.

---

### `src/docbuilder/context.py` (context/provider, transform)

**Analog:** `src/docbuilder/context.py` (lines 1-24)

**Imports pattern** (lines 1-7):
```python
"""Build context shared between the CLI and renderers."""

from pydantic import BaseModel

from docbuilder.config import Config
from docbuilder.output.paths import BuildPaths, build_paths
from docbuilder.templates.loader import Template, load_templates
```

**Core context pattern** (lines 10-24):
```python
class BuildContext(BaseModel, frozen=True):
    """Immutable context for one build."""

    paths: BuildPaths
    config: Config
    templates: dict[str, Template]


def build_context(config: Config) -> BuildContext:
    """Construct a ``BuildContext`` from a ``Config``."""
    return BuildContext(
        paths=build_paths(config.output.dir),
        config=config,
        templates=load_templates(config),
    )
```

**Pattern to copy:** Add a `style_set` field to `BuildContext` and compute it from `config` in `build_context()`. Keep the `frozen=True` immutability model.

---

### `src/docbuilder/render/style.py` (utility, transform)

**Analog:** `src/docbuilder/render/faithful.py` (lines 1-285)

**Imports pattern** (lines 1-23):
```python
"""Faithful render helpers that preserve source .docx formatting in HTML/PPTX.

The helpers here are the shared substrate used by template renderers. They treat
``Recipe.blocks`` as the canonical representation of the source document and emit
output that keeps fonts, sizes, colors, bold/italic/underline, headings, lists,
inline images, and paragraph spacing wherever the target format allows.
"""

from __future__ import annotations

import html
import os
from pathlib import Path
from typing import TYPE_CHECKING

from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Pt

from docbuilder.ir.models import Block, Image, Role, TextRun
```

**Pydantic model + type alias pattern** (from `src/docbuilder/ir/models.py`, lines 1-21):
```python
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

Role = Literal["title", "heading_1", "heading_2", "ingredients", "steps", "notes", "body"]


class TextRun(BaseModel):
    """A single run of text with inline formatting."""

    text: str
    bold: bool = False
    italic: bool = False
    underline: bool = False
    font_name: str | None = None
    font_size_pt: float | None = None
    color: str | None = None
```

**PPTX color application pattern** (from `src/docbuilder/render/faithful.py`, lines 150-165):
```python
def _pptx_run(paragraph: _Paragraph, run: TextRun) -> None:
    """Add a run to a python-pptx paragraph, preserving formatting."""
    p_run = paragraph.add_run()
    p_run.text = run.text
    if run.font_name:
        p_run.font.name = run.font_name
    if run.font_size_pt:
        p_run.font.size = Pt(run.font_size_pt)
    if run.color:
        try:
            p_run.font.color.rgb = RGBColor.from_string(run.color.lstrip("#"))
        except Exception:
            pass
    p_run.font.bold = run.bold
    p_run.font.italic = run.italic
    p_run.font.underline = run.underline
```

**Pattern to copy:** Define `StyleToken` as a Pydantic model with optional fields, define `StyleSet` as a frozen dataclass-like helper holding `Config` and `template_overrides`, implement `resolve(role, template=None)` with fallback defaults → global styles → per-template overrides using `model_dump(exclude_none=True)` + `model_copy(update=...)`, and provide `apply_to_run(run, role, template=None)` / `apply_to_paragraph(paragraph, role, template=None)` helpers that resolve the token internally and then wrap the color application in `try/except`.

---

### `src/docbuilder/render/html.py` (renderer, file-I/O)

**Analog:** `src/docbuilder/render/html.py` (lines 1-71)

**Imports pattern** (lines 1-13):
```python
"""Render the HTML book preview."""

import shutil
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.context import BuildContext
from docbuilder.ingest.book_tree import BookTree
from docbuilder.ir.models import Recipe
from docbuilder.ir.section_role import fold_accent
from docbuilder.render.toc import build_toc_tree
from docbuilder.templates.loader import Template
```

**CSS file copy pattern** (lines 35-38):
```python
    # Copy the CSS file.
    css_src = Path("src/docbuilder/render/chrome/static/book.css")
    if css_src.exists():
        shutil.copy(css_src, staging / "book.css")
```

**Jinja2 environment pattern** (lines 30-33):
```python
    env = Environment(
        loader=FileSystemLoader("src/docbuilder/render/chrome"),
        autoescape=select_autoescape(["html", "xml"]),
    )
```

**Staging write pattern** (lines 22-28):
```python
    staging = ctx.paths.staging
    images_dir = staging / "images"
    pages_dir = staging / "pages"
    images_dir.mkdir(parents=True, exist_ok=True)
    pages_dir.mkdir(parents=True, exist_ok=True)
```

**Pattern to copy:** Replace the `shutil.copy` of a static `book.css` with generated CSS written to `staging / "book.css"`. Generate the CSS string from the `BuildContext.style_set` (or inline Python/Jinja2) and use `Path.write_text()` to write it atomically.

---

### `src/docbuilder/render/faithful.py` (utility, transform)

**Analog:** `src/docbuilder/render/faithful.py` (lines 43-106)

**HTML run pattern** (lines 43-62):
```python
def _html_run(run: TextRun) -> str:
    text = html.escape(run.text)
    if not text:
        return ""
    style_parts: list[str] = []
    if run.font_name:
        style_parts.append(f"font-family: {html.escape(run.font_name)}")
    if run.font_size_pt:
        style_parts.append(f"font-size: {run.font_size_pt:.1f}pt")
    if run.color:
        style_parts.append(f"color: {html.escape(run.color)}")
    if run.bold:
        text = f"<strong>{text}</strong>"
    if run.italic:
        text = f"<em>{text}</em>"
    if run.underline:
        text = f"<u>{text}</u>"
    if style_parts:
        text = f'<span style="{"; ".join(style_parts)}">{text}</span>'
    return text
```

**HTML block wrapper pattern** (lines 72-90):
```python
def _html_block_open(block: Block) -> tuple[str, str]:
    """Return (opening tag, closing tag) for a text/list block based on role."""
    role = block.role
    style_parts: list[str] = []
    if block.space_before_pt is not None:
        style_parts.append(f"margin-top: {block.space_before_pt:.1f}pt")
    if block.space_after_pt is not None:
        style_parts.append(f"margin-bottom: {block.space_after_pt:.1f}pt")
    style = f' style="{"; ".join(style_parts)}"' if style_parts else ""

    if role == "title":
        return f"<h1{style}>", "</h1>"
    if role == "heading_1":
        return f"<h2{style}>", "</h2>"
    if role == "heading_2":
        return f"<h3{style}>", "</h3>"
    if block.kind == "list":
        return f"<li{style}>", "</li>"
    return f"<p{style}>", "</p>"
```

**Pattern to copy:** Add a `force_style: bool` parameter to `_html_run` (and propagate to `html_block`/`html_blocks`) that suppresses inline `font-family`, `font-size`, and `color` so CSS classes can override source formatting. Keep bold/italic/underline tags.

---

### `src/docbuilder/templates/_builtins/simple/render_html.py` (component, file-I/O)

**Analog:** `src/docbuilder/templates/_builtins/simple/render_html.py` (lines 1-161)

**Imports pattern** (lines 1-15):
```python
"""Simple HTML renderer matching the reference layout."""

import html
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.context import BuildContext
from docbuilder.ir.models import Block, Recipe
from docbuilder.ir.section_role import fold_accent
from docbuilder.render.faithful import (
    _html_block_image,
    html_blocks,
    page_relative_dir,
)
```

**Hardcoded color constants** (lines 18-20):
```python
# Reference-layout accent colours (from source .docx).
_TITLE_COLOR = "#F75D5D"
_SUBTITLE_COLOR = "#6D9EEB"
```

**Jinja2 render + output pattern** (lines 121-128):
```python
    page_html = template.render(
        title=recipe.title,
        base_path=base_path,
        content=content,
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{recipe.recipe_id}.html").write_text(page_html, encoding="utf-8")
```

**Structural title HTML pattern** (lines 99-106):
```python
    content = f"""<div class="recipe-simple">
  <header class="recipe-header">
    <div class="recipe-title-block">
      <h1 class="recipe-title">{html.escape(recipe.title)}</h1>
      {subtitle_html}
    </div>
```

**Section heading HTML pattern** (lines 110-114):
```python
  <h2 class="recipe-section-heading">Ingrédients</h2>
  <div class="recipe-ingredients">
    {html_blocks(ingredients_blocks, image_base=image_base)}
  </div>
  <h2 class="recipe-section-heading">Préparation</h2>
```

**Pattern to copy:** Remove hardcoded `_TITLE_COLOR` / `_SUBTITLE_COLOR` constants; rely on the generated CSS classes (`.recipe-title`, `.recipe-subtitle`, `.recipe-section-heading`, `.recipe-intro`, `.recipe-ingredients`, `.recipe-steps`, `.recipe-notes`). Call `html_blocks(..., force_style=True)` for structural sections so config styles override source formatting. Keep inline bold/italic/underline.

---

### `src/docbuilder/templates/_builtins/simple/render_pptx.py` (component, transform)

**Analog:** `src/docbuilder/templates/_builtins/simple/render_pptx.py` (lines 1-282)

**Imports pattern** (lines 1-10):
```python
"""Simple PPTX renderer matching the reference layout."""

from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from docbuilder.context import BuildContext
from docbuilder.ir.models import Block, Recipe
from docbuilder.ir.section_role import fold_accent
from docbuilder.render.faithful import pptx_add_blocks, pptx_add_image
```

**Hardcoded typography constants** (lines 23-26):
```python
# Colours taken from the source .docx (coral/salmon title, blue subtitle).
_TITLE_COLOR = RGBColor.from_string("F75D5D")
_SUBTITLE_COLOR = RGBColor.from_string("6D9EEB")
_HEADING_COLOR = RGBColor.from_string("F75D5D")
```

**Run styling helper** (lines 29-41):
```python
def _apply_run_font(paragraph, *, size_pt=None, color=None, name=None, bold=None, italic=None):
    """Apply font styling to every run in a paragraph."""
    for run in paragraph.runs:
        if size_pt is not None:
            run.font.size = Pt(size_pt)
        if color is not None:
            run.font.color.rgb = color
        if name is not None:
            run.font.name = name
        if bold is not None:
            run.font.bold = bold
        if italic is not None:
            run.font.italic = italic
```

**Plain text styling helper** (lines 44-53):
```python
def _set_text_styled(text_frame, text, *, size_pt, color, name, bold=False, align=PP_ALIGN.LEFT):
    """Replace the contents of ``text_frame`` with styled plain text."""
    text_frame.text = text
    p = text_frame.paragraphs[0]
    p.alignment = align
    run = p.runs[0]
    run.font.size = Pt(size_pt)
    run.font.color.rgb = color
    run.font.name = name
    run.font.bold = bold
```

**Title styling application** (lines 78-95):
```python
    # ---- Title (top-left, large coral/salmon serif) ----
    title_box = slide.shapes.add_textbox(
        Inches(_LEFT_COL_X), Inches(_MARGIN), Inches(_LEFT_COL_W), Inches(1.0)
    )
    title_tf = title_box.text_frame
    title_tf.word_wrap = True
    title_blocks = [b for b in recipe.blocks if b.role == "title"]
    pptx_add_blocks(title_tf, title_blocks)
    if not title_tf.text.strip():
        title_tf.text = recipe.title
    for paragraph in title_tf.paragraphs:
        paragraph.alignment = PP_ALIGN.LEFT
        _apply_run_font(
            paragraph,
            size_pt=28,
            color=_TITLE_COLOR,
            name="Georgia",
        )
```

**Section heading helper** (lines 202-216):
```python
def _section_heading(slide, text: str, top_in: float) -> None:
    """Add a centered red/pink section heading."""
    box = slide.shapes.add_textbox(
        Inches(_MARGIN), Inches(top_in), Inches(_SLIDE_W - 2 * _MARGIN), Inches(0.35)
    )
    tf = box.text_frame
    _set_text_styled(
        tf,
        text,
        size_pt=18,
        color=_HEADING_COLOR,
        name="Georgia",
        bold=True,
        align=PP_ALIGN.CENTER,
    )
```

**Pattern to copy:** Replace `_apply_run_font(..., size_pt=28, color=_TITLE_COLOR, name="Georgia")` with `style_set.apply_to_paragraph(paragraph, "title", template="simple")`. Replace `_set_text_styled` calls with `style_set.apply_to_run(run, "section_heading")` (or `apply_to_text_frame`). Replace the hardcoded `_TITLE_COLOR`, `_SUBTITLE_COLOR`, `_HEADING_COLOR` with resolved tokens.

---

### `src/docbuilder/templates/_builtins/image-top/render_html.py` (component, file-I/O)

**Analog:** `src/docbuilder/templates/_builtins/simple/render_html.py` (lines 1-161)

**Pattern to copy:** Use the same CSS-class-based approach. Replace the bare `<h1>` with `<h1 class="recipe-title">` and add a wrapper class matching the template. Do not emit inline source styles for the title (or call `html_blocks` with `force_style=True` for structural blocks).

---

### `src/docbuilder/templates/_builtins/image-top/render_pptx.py` (component, transform)

**Analog:** `src/docbuilder/templates/_builtins/image-top/render_pptx.py` (lines 1-41)

**Title render pattern** (lines 16-21):
```python
    title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(5), Inches(0.6))
    title_tf = title_box.text_frame
    title_tf.word_wrap = True
    pptx_add_blocks(title_tf, [b for b in recipe.blocks if b.role == "title"])
    if not title_tf.text.strip():
        title_tf.text = recipe.title
```

**Pattern to copy:** After `pptx_add_blocks`, apply the resolved `title` token to the title paragraph/runs using `style_set.apply_to_paragraph(title_tf.paragraphs[0], "title", template="image-top")`. Do the same for body blocks using the `body` token.

---

### `src/docbuilder/templates/_builtins/image-left/render_html.py` (component, file-I/O)

**Analog:** `src/docbuilder/templates/_builtins/simple/render_html.py` (lines 1-161)

**Pattern to copy:** Same as image-top HTML: use `<h1 class="recipe-title">` and wrap in `<div class="image-left">`. Rely on generated CSS classes for typography.

---

### `src/docbuilder/templates/_builtins/image-left/render_pptx.py` (component, transform)

**Analog:** `src/docbuilder/templates/_builtins/image-left/render_pptx.py` (lines 1-39)

**Pattern to copy:** After title and body blocks are added, apply `style_set.apply_to_paragraph()` / `apply_to_run()` for `title` and `body` tokens with the template name `"image-left"`.

---

### `src/docbuilder/templates/_builtins/two-column/render_html.py` (component, file-I/O)

**Analog:** `src/docbuilder/templates/_builtins/two-column/render_html.py` (lines 1-56)

**Hardcoded section heading HTML pattern** (lines 35-46):
```python
    content = f"""
<h1>{recipe.title}</h1>
<div class="two-column">
  <div class="col">
    <h2>Ingrédients</h2>
    {left}
  </div>
  <div class="col">
    <h2>Préparation</h2>
    {right}
  </div>
</div>
{extra}
"""
```

**Pattern to copy:** Replace `<h1>` with `<h1 class="recipe-title">` and `<h2>Ingrédients</h2>` / `<h2>Préparation</h2>` with `<h2 class="recipe-section-heading">Ingrédients</h2>` etc. Use the `section_heading` token class for hardcoded headings.

---

### `src/docbuilder/templates/_builtins/two-column/render_pptx.py` (component, transform)

**Analog:** `src/docbuilder/templates/_builtins/two-column/render_pptx.py` (lines 1-33)

**Pattern to copy:** After title/ingredients/steps text is added, apply the `title`, `ingredients`, and `steps` tokens to the respective paragraphs via `style_set.apply_to_paragraph()`. Use template name `"two-column"`.

---

### `src/docbuilder/templates/_builtins/cover/render_pptx.py` (component, transform)

**Analog:** `src/docbuilder/templates/_builtins/cover/render_pptx.py` (lines 1-20)

**Hardcoded section divider styling** (lines 11-20):
```python
def render_pptx(section_name: str, ctx: BuildContext, presentation: object) -> None:
    """Add a section divider slide."""
    slide_layout = presentation.slide_layouts[6]
    slide = presentation.slides.add_slide(slide_layout)
    box = slide.shapes.add_textbox(Inches(0.5), Inches(3.5), Inches(5), Inches(2))
    tf = box.text_frame
    tf.text = section_name
    tf.paragraphs[0].font.size = Pt(36)
    tf.paragraphs[0].font.name = "Calibri"
    tf.paragraphs[0].alignment = 1  # PP_ALIGN.CENTER
```

**Pattern to copy:** Replace the hardcoded `Pt(36)` / `"Calibri"` with `style_set.apply_to_paragraph(tf.paragraphs[0], "title", template="cover")` (per research recommendation: use the `title` token for the section divider title). Keep the centered alignment.

---

### `src/docbuilder/templates/_builtins/cover/render_html.py` (component, file-I/O)

**Analog:** `src/docbuilder/templates/_builtins/cover/render_html.py` (lines 1-21)

**Pattern to copy:** If the section divider needs config-driven typography, ensure the Jinja2 template `_section_divider.html.j2` uses a class (`recipe-title` or `recipe-section-heading`) that is styled by the generated CSS.

---

### `src/docbuilder/render/chrome/static/book.css` (config/asset, file-I/O)

**Analog:** `src/docbuilder/render/chrome/static/book.css` (lines 1-158)

**Base CSS patterns** (lines 5-73):
```css
body {
  font-family: serif;
  line-height: 1.6;
  width: 8.5in;
  min-height: 11in;
  margin: 2rem auto;
  padding: 1in;
  color: #222;
  background: #fff;
  box-shadow: 0 0 10px rgba(0, 0, 0, 0.15);
  box-sizing: border-box;
}

@media print {
  @page {
    size: 8.5in 11in;
    margin: 1in;
  }

  body {
    margin: 0;
    box-shadow: none;
  }
}

.book-nav {
  margin-bottom: 1rem;
  font-size: 0.9rem;
}
```

**Token-based CSS pattern** (lines 80-132):
```css
/* Simple / default recipe layout */
.recipe-simple {
  --title-color: #F75D5D;
  --subtitle-color: #6D9EEB;
}

.recipe-title {
  font-family: Georgia, "Times New Roman", serif;
  font-size: 2.2rem;
  color: var(--title-color) !important;
  margin: 0;
  line-height: 1.1;
}

.recipe-subtitle {
  font-family: Arial, Helvetica, sans-serif;
  font-size: 1rem;
  color: var(--subtitle-color);
  margin: 0.25rem 0 0;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.recipe-section-heading {
  text-align: center;
  font-family: Georgia, "Times New Roman", serif;
  color: var(--title-color);
  margin: 1rem 0 0.5rem;
}

.recipe-intro {
  font-style: italic;
  margin: 0.5rem 0 1rem;
}
```

**Pattern to copy:** Split the CSS into (a) a static base file with page geometry, nav, print, layout structure, and (b) a generated token section produced by `render/html.py` that writes CSS classes for each token (e.g., `.style-title`, `.style-section-heading`, `.style-body`) with `font-family`, `font-size`, `color`, `font-weight`, `font-style`. The generated CSS can either use CSS variables or direct class definitions. Keep the existing class names (`.recipe-title`, `.recipe-section-heading`, etc.) so templates do not need to change their wrapper HTML.

---

### `docbuilder.toml` (config, file-I/O)

**Analog:** `docbuilder.toml` (lines 1-28)

**Existing config shape** (lines 4-28):
```toml
# DocBuilder configuration
# TOML 1.0 — quote all non-ASCII keys

[source]
root = "data/Recettes"

[output]
dir = ".build/book"
page_width_in = 8.5
page_height_in = 11

[templates]
default = "simple"

[templates.recipes]
# Example: "tarte-ancienne" = "simple"

[toc]
order = [
  "Entrées",
  ...
]
```

**Pattern to copy:** Add optional `[styles.title]`, `[styles.section_heading]`, `[styles.body]`, `[styles.ingredients]`, `[styles.steps]`, `[styles.notes]` tables with example fields (`font_family`, `size_pt`, `color`, `bold`, `italic`). Add an example `[template_overrides.simple.title]` to demonstrate per-template override syntax.

---

### `tests/unit/test_config.py` (test, request-response)

**Analog:** `tests/unit/test_config.py` (lines 1-79)

**Imports pattern** (lines 1-8):
```python
"""Tests for configuration loading and validation."""

import unicodedata
from pathlib import Path

import pytest

from docbuilder.config import ConfigError, load_docbuilder_toml
```

**TOML test fixture pattern** (lines 23-36):
```python
def test_missing_source_table_raises() -> None:
    """A TOML without [source] must raise a clear ConfigError."""
    config_text = "[output]\ndir = '.build/book'\n"
    path = Path("missing_source.toml")
    path.write_text(config_text, encoding="utf-8")
    try:
        with pytest.raises(ConfigError) as exc_info:
            load_docbuilder_toml(path)
        assert (
            "source" in exc_info.value.message.lower()
            or "validation" in exc_info.value.message.lower()
        )
    finally:
        path.unlink(missing_ok=True)
```

**Pattern to copy:** Add tests that write a temporary TOML with `[styles.title]` and `[template_overrides.simple.title]` and assert the loaded `Config` has the expected values. Use `tmp_path` for the file and clean up with `try/finally` or `pytest` fixtures.

---

### `tests/unit/test_style.py` (test, request-response)

**Analog:** `tests/unit/test_assign.py` (lines 1-102)

**Pure-data test pattern** (lines 13-24):
```python
def _default_config() -> Config:
    return Config(source=SourceConfig(root=Path("data/Recettes")))


def test_assign_global_default() -> None:
    config = _default_config()
    config.templates.default = "simple"
    templates = load_templates(config)
    recipe = Recipe(recipe_id="x", source_path=Path("x.docx"), title="X")
    template = assign_recipe(recipe, config, templates)
    assert template.manifest.name == "simple"
    assert recipe.template_name == "simple"
```

**Pydantic model round-trip pattern** (from `tests/unit/test_section_role.py`, lines 56-62):
```python
def test_recipe_json_round_trip() -> None:
    recipe = Recipe(recipe_id="x", source_path="/tmp/x.docx", title="T")
    restored = Recipe.model_validate_json(recipe.model_dump_json())
    assert restored.recipe_id == "x"
    assert restored.title == "T"
    assert restored.blocks == []
    assert restored.images == []
```

**Pattern to copy:** Write pure-data tests for `StyleSet` without requiring PPTX or CLI. Use `Config(source=SourceConfig(root=Path(...)))` with style fields set, then assert `style_set.resolve("title")` returns the merged token with fallback defaults applied. Test field-by-field merge: global override only `color`, template override only `bold`, and verify the resolved token has the default `font_family`/`size_pt`, global `color`, and template `bold`.

---

### `src/docbuilder/render/pptx.py` (orchestrator, transform)

**Analog:** `src/docbuilder/render/pptx.py` (lines 1-57)

**Pattern to copy:** No changes expected for this file in Phase 2. It orchestrates the PPTX build and passes `BuildContext` to templates. The `StyleSet` will be consumed via `ctx` in each template's `render_pptx` function.

---

## Shared Patterns

### Pydantic Nested Config Models

**Source:** `src/docbuilder/config.py` (lines 19-65)
**Apply to:** `src/docbuilder/config.py`

Use nested `BaseModel` subclasses for each logical config table. Add `StyleToken` (fields: `font_family`, `size_pt`, `color`, `bold`, `italic`) and `StyleConfig` (one `StyleToken` per token name). Use a `dict[str, dict[Role, StyleToken]]` for `template_overrides` with `Field(default_factory=dict)`.

### Field-by-Field Merge

**Source:** `02-RESEARCH.md` Pattern 2
**Apply to:** `src/docbuilder/render/style.py`

```python
merged = base.model_copy(update=global_token.model_dump(exclude_none=True))
if template and template in self.overrides and token in self.overrides[template]:
    override = self.overrides[template][token]
    merged = merged.model_copy(update=override.model_dump(exclude_none=True))
return merged
```

### PPTX Font Application

**Source:** `src/docbuilder/render/faithful.py` (lines 150-165)
**Apply to:** `src/docbuilder/render/style.py`, all `render_pptx.py` files

`StyleSet.apply_to_paragraph(paragraph, role, template=None)` and `StyleSet.apply_to_run(run, role, template=None)` resolve the merged `StyleToken` for the role/template and then apply the fields below to each python-pptx run:

```python
if token.font_family:
    p_run.font.name = token.font_family
if token.size_pt:
    p_run.font.size = Pt(token.size_pt)
if token.color:
    try:
        p_run.font.color.rgb = RGBColor.from_string(token.color.lstrip("#"))
    except Exception:
        pass
if token.bold is not None:
    p_run.font.bold = token.bold
if token.italic is not None:
    p_run.font.italic = token.italic
```

### HTML Inline Style Suppression

**Source:** `src/docbuilder/render/faithful.py` (lines 43-62)
**Apply to:** `src/docbuilder/render/faithful.py`, all `render_html.py` files

Add a `force_style: bool` parameter to `_html_run` and `html_block`/`html_blocks`. When `True`, do not emit `font-family`, `font-size`, or `color` inline styles; rely on the parent CSS class. Preserve bold/italic/underline semantic tags.

### Generated CSS File

**Source:** `src/docbuilder/render/html.py` (lines 35-38)
**Apply to:** `src/docbuilder/render/html.py`

Replace `shutil.copy(css_src, staging / "book.css")` with:
```python
(staging / "book.css").write_text(generate_book_css(ctx.style_set), encoding="utf-8")
```

### Jinja2 Environment Setup

**Source:** `src/docbuilder/render/html.py` (lines 30-33)
**Apply to:** `src/docbuilder/render/html.py` (CSS generation), template renderers

```python
env = Environment(
    loader=FileSystemLoader("src/docbuilder/render/chrome"),
    autoescape=select_autoescape(["html", "xml"]),
)
```

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `src/docbuilder/render/style.py` | utility | transform | Brand-new module; no existing style-resolution helper exists. Use `src/docbuilder/render/faithful.py` for font-application APIs and `02-RESEARCH.md` Pattern 2 for the merge algorithm. |

## Metadata

**Analog search scope:** `src/docbuilder/**/*.py`, `src/docbuilder/render/chrome/**/*`, `tests/**/*.py`, `docbuilder.toml`
**Files scanned:** 40+
**Pattern extraction date:** 2026-07-21
