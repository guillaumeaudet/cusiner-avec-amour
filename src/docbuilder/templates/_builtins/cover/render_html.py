"""Cover HTML renderer for section divider pages."""

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docbuilder.config import StyleToken
from docbuilder.context import BuildContext
from docbuilder.render.faithful import page_relative_dir
from docbuilder.templates.manifest import Margins


def _inline_style(token: StyleToken) -> str:
    """The token's typography as an inline CSS declaration (dividers are
    chrome: no source formatting to reproduce, so the config tokens rule)."""
    rules: list[str] = []
    if token.font_family:
        rules.append(f"font-family: '{token.font_family}', serif")
    if token.size_pt:
        rules.append(f"font-size: {token.size_pt}pt")
    if token.color:
        rules.append(f"color: {token.color}")
    if token.bold:
        rules.append("font-weight: bold")
    if token.italic:
        rules.append("font-style: italic")
    return "; ".join(rules)


def render_html(
    section_name: str,
    ctx: BuildContext,
    out_dir: Path,
    margins: Margins | None = None,
    chapter_name: str = "",
) -> None:
    """Render a section divider page."""
    margins = margins or Margins()
    env = Environment(
        loader=FileSystemLoader("src/docbuilder/render/chrome"),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("_section_divider.html.j2")
    base_path = page_relative_dir(out_dir, ctx.paths.staging)

    # Optional horizontal rule between the chapter line and the section
    # name; only configured dividers with a chapter line show it.
    rule = ctx.style_set.config.divider_rule if chapter_name else None
    rule_css = ""
    if rule is not None:
        rule_css = (
            f"width: {rule.width_pct}%;"
            f" border: none;"
            f" border-top: {rule.thickness_pt}pt solid {rule.color};"
            f" margin: {rule.space_above_pt}pt auto {rule.space_below_pt}pt auto;"
        )

    html = template.render(
        section_name=section_name,
        chapter_name=chapter_name,
        chapter_style=_inline_style(ctx.style_set.resolve("divider_chapter", template="cover")),
        section_style=_inline_style(ctx.style_set.resolve("divider_section", template="cover")),
        rule_css=rule_css,
        base_path=base_path,
        margin_top=margins.top,
        margin_bottom=margins.bottom,
        margin_left=margins.left,
        margin_right=margins.right,
        page_width=ctx.config.output.page_width_in,
        page_height=ctx.config.output.page_height_in,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html, encoding="utf-8")
