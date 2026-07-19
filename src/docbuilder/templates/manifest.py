"""Pydantic schema for template.json manifests."""

from pydantic import BaseModel, Field

from docbuilder.ir import Role


class TemplateManifest(BaseModel):
    """Schema for a template's ``template.json`` file."""

    name: str = Field(..., min_length=1)
    description: str = ""
    fields: list[Role] = []
    html_renderer: str = "render_html.py"
    pptx_renderer: str = "render_pptx.py"
