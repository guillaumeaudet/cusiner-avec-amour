"""Pydantic schema for template.json manifests."""

from pydantic import BaseModel, Field, field_validator

from docbuilder.ir import Role


class Margins(BaseModel):
    """Per-side margins for a template, in inches."""

    top: float = Field(default=0.75, ge=0)
    bottom: float = Field(default=0.75, ge=0)
    left: float = Field(default=0.75, ge=0)
    right: float = Field(default=0.75, ge=0)

    @field_validator("top", "bottom", "left", "right", mode="before")
    @classmethod
    def _coerce_numeric_strings(cls, value: object) -> object:
        """TOML may represent floats as strings; accept them if numeric."""
        if isinstance(value, str):
            try:
                return float(value)
            except ValueError as exc:
                raise ValueError(f"margin must be numeric, got {value!r}") from exc
        return value

    def content_box(
        self, slide_width_in: float, slide_height_in: float
    ) -> tuple[float, float, float, float]:
        """Return the content box (x, y, width, height) inside these margins."""
        x = self.left
        y = self.top
        width = slide_width_in - self.left - self.right
        height = slide_height_in - self.top - self.bottom
        return x, y, width, height


class TemplateManifest(BaseModel):
    """Schema for a template's ``template.json`` file."""

    name: str = Field(..., min_length=1)
    description: str = ""
    fields: list[Role] = []
    html_renderer: str = "render_html.py"
    pptx_renderer: str = "render_pptx.py"
    margins: Margins = Margins()
