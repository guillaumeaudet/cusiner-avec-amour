"""Style resolution helpers for template-driven typography."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pptx.dml.color import RGBColor
from pptx.util import Pt

from docbuilder.config import StyleConfig, StyleRole, StyleToken

if TYPE_CHECKING:
    from pptx.text.text import _Paragraph


FALLBACK_TOKENS: dict[StyleRole, StyleToken] = {
    "title": StyleToken(
        font_family="Georgia",
        size_pt=28.0,
        color="#F75D5D",
    ),
    "section_heading": StyleToken(
        font_family="Georgia",
        size_pt=18.0,
        color="#F75D5D",
        bold=True,
    ),
    # Section divider slides. "divider_chapter" is the smaller line shown
    # above the section name; "divider_section" is the section name itself.
    "divider_section": StyleToken(
        font_family="Georgia",
        size_pt=28.0,
        color="#F75D5D",
    ),
    "divider_chapter": StyleToken(
        font_family="Georgia",
        size_pt=20.0,
        color="#F75D5D",
        bold=True,
    ),
    "body": StyleToken(
        font_family="Georgia",
        size_pt=11.0,
        color="#222222",
    ),
    "ingredients": StyleToken(
        font_family="Georgia",
        size_pt=11.0,
        color="#222222",
    ),
    "steps": StyleToken(
        font_family="Georgia",
        size_pt=11.0,
        color="#222222",
    ),
    "notes": StyleToken(
        font_family="Georgia",
        size_pt=11.0,
        color="#222222",
    ),
}


class StyleSet:
    """Resolve typography tokens for structural roles with fallback defaults.

    Chrome-only: these tokens are used exclusively for *generated* content that
    has no source formatting to reproduce (section-divider slides, TOC, cover).
    Recipe content is rendered source-faithfully by docbuilder.render.faithful
    and never passes through StyleSet.
    """

    def __init__(
        self,
        config: StyleConfig,
        overrides: dict[str, dict[StyleRole, StyleToken]],
    ) -> None:
        self.config = config
        self.overrides = overrides

    def resolve(self, role: StyleRole, template: str | None = None) -> StyleToken:
        """Resolve a fully populated token for ``role`` and optional ``template``.

        Merge order: fallback defaults → global styles → per-template overrides,
        field by field.
        """
        base = FALLBACK_TOKENS[role]
        global_token = getattr(self.config, role)
        merged = base.model_copy(update=global_token.model_dump(exclude_none=True))
        if template and template in self.overrides and role in self.overrides[template]:
            override = self.overrides[template][role]
            merged = merged.model_copy(update=override.model_dump(exclude_none=True))
        return merged

    def apply_to_run(self, p_run, role: StyleRole, template: str | None = None) -> None:
        """Apply the resolved token for ``role`` to a python-pptx run."""
        token = self.resolve(role, template=template)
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

    def apply_to_paragraph(
        self, paragraph: "_Paragraph", role: StyleRole, template: str | None = None
    ) -> None:
        """Apply the resolved token to every run in ``paragraph``.

        If the paragraph has no runs, set paragraph-level font properties as a
        fallback so plain text assigned via ``paragraph.text`` still picks up
        the style.
        """
        token = self.resolve(role, template=template)
        if paragraph.runs:
            for run in paragraph.runs:
                self._apply_token_to_run(run.font, token)
        else:
            self._apply_token_to_run(paragraph.font, token)

    def _apply_token_to_run(self, font, token: StyleToken) -> None:
        """Apply non-None token fields to a python-pptx font/run object."""
        if token.font_family:
            font.name = token.font_family
        if token.size_pt:
            font.size = Pt(token.size_pt)
        if token.color:
            try:
                font.color.rgb = RGBColor.from_string(token.color.lstrip("#"))
            except Exception:
                pass
        if token.bold is not None:
            font.bold = token.bold
        if token.italic is not None:
            font.italic = token.italic
