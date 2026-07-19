"""Template loading and assignment."""

from docbuilder.templates.assign import TemplateLookupError, assign_recipe
from docbuilder.templates.loader import Template, TemplateLoadError, load_templates
from docbuilder.templates.manifest import TemplateManifest

__all__ = [
    "Template",
    "TemplateLoadError",
    "TemplateLookupError",
    "TemplateManifest",
    "assign_recipe",
    "load_templates",
]
