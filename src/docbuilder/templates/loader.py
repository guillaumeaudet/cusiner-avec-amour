"""Discover and load builtin + user templates."""

import importlib.util
import inspect
import logging
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, ValidationError

from docbuilder.config import Config
from docbuilder.ir import Role
from docbuilder.templates.manifest import TemplateManifest

logger = logging.getLogger("docbuilder")


class TemplateLoadError(Exception):
    """Raised when a template manifest or renderer cannot be loaded."""

    def __init__(self, name: str, reason: str) -> None:
        super().__init__(f"Template '{name}': {reason}")
        self.name = name
        self.reason = reason


class Template(BaseModel, frozen=True):
    """Loaded template with manifest and render callables.

    ``page_counter`` is an optional ``count_pptx_pages(recipe, ctx[, margins])``
    callable: templates that can render a recipe on multiple slides export
    it so the book writer can precompute deck page numbers (index-mode TOC).
    Templates without it always count as one slide.
    """

    manifest: TemplateManifest
    html_render: Callable[..., object]
    pptx_render: Callable[..., object]
    page_counter: Callable[..., Any] | None = None
    path: Path


BUILTIN_DIR = Path(__file__).parent / "_builtins"


def _load_module(path: Path, name: str) -> object:
    """Load a Python module from an arbitrary path."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise TemplateLoadError(name, f"cannot create module spec for {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_template_dir(directory: Path) -> Template:
    manifest_path = directory / "template.json"
    if not manifest_path.exists():
        raise TemplateLoadError(directory.name, f"missing {manifest_path}")

    try:
        manifest = TemplateManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        raise TemplateLoadError(directory.name, f"invalid template.json: {exc}") from exc

    html_path = directory / manifest.html_renderer
    pptx_path = directory / manifest.pptx_renderer

    for required in (html_path, pptx_path):
        if not required.exists():
            raise TemplateLoadError(manifest.name, f"missing renderer file {required}")

    html_module = _load_module(html_path, f"{manifest.name}.render_html")
    pptx_module = _load_module(pptx_path, f"{manifest.name}.render_pptx")

    if not hasattr(html_module, "render_html"):
        raise TemplateLoadError(manifest.name, f"{html_path} must export render_html")
    if not hasattr(pptx_module, "render_pptx"):
        raise TemplateLoadError(manifest.name, f"{pptx_path} must export render_pptx")

    # Curry the template's declared margins and the divider chapter into each
    # renderer so templates can be configured per-side without hardcoding
    # values in the renderer code.
    # For backward compatibility with user templates that predate margins or
    # the divider chapter, only pass a argument when the renderer's signature
    # accepts it.
    margins = manifest.margins
    _html_params = inspect.signature(html_module.render_html).parameters
    _pptx_params = inspect.signature(pptx_module.render_pptx).parameters

    def _html_render(*args: object, **kwargs: object) -> object:
        if "margins" in _html_params:
            kwargs["margins"] = margins
        if "chapter_name" in _html_params:
            kwargs["chapter_name"] = kwargs.get("chapter_name", "")
        return html_module.render_html(*args, **kwargs)

    def _pptx_render(*args: object, **kwargs: object) -> object:
        if "margins" in _pptx_params:
            kwargs["margins"] = margins
        if "chapter_name" in _pptx_params:
            kwargs["chapter_name"] = kwargs.get("chapter_name", "")
        return pptx_module.render_pptx(*args, **kwargs)

    page_counter: Callable[..., object] | None = None
    if hasattr(pptx_module, "count_pptx_pages"):
        _count_params = inspect.signature(pptx_module.count_pptx_pages).parameters

        def _page_counter(*args: object, **kwargs: object) -> object:
            if "margins" in _count_params:
                kwargs["margins"] = margins
            return pptx_module.count_pptx_pages(*args, **kwargs)

        page_counter = _page_counter

    return Template(
        manifest=manifest,
        html_render=_html_render,
        pptx_render=_pptx_render,
        page_counter=page_counter,
        path=directory,
    )


def load_templates(config: Config) -> dict[str, Template]:
    """Load builtin templates and any user templates.

    User templates override builtins on name conflict.
    """
    templates: dict[str, Template] = {}

    # Builtins first.
    if BUILTIN_DIR.is_dir():
        for directory in sorted(BUILTIN_DIR.iterdir()):
            if not directory.is_dir():
                continue
            try:
                template = _load_template_dir(directory)
            except TemplateLoadError as exc:
                raise exc
            templates[template.manifest.name] = template

    # User templates override.
    if config.templates.user_dir is not None and config.templates.user_dir.is_dir():
        for directory in sorted(config.templates.user_dir.iterdir()):
            if not directory.is_dir():
                continue
            template = _load_template_dir(directory)
            if template.manifest.name in templates:
                logger.warning(
                    "User template '%s' overrides builtin template",
                    template.manifest.name,
                )
            templates[template.manifest.name] = template

    # Warn about declared fields that are absent in the IR Role enum.
    for template in templates.values():
        for field in template.manifest.fields:
            if field not in Role.__args__:  # type: ignore[attr-defined]
                logger.warning(
                    "template '%s' declares unknown role '%s'",
                    template.manifest.name,
                    field,
                )

    return templates
