"""Render package."""

from docbuilder.render.html import write_html_book
from docbuilder.render.pptx import write_pptx_book
from docbuilder.render.toc import (
    TocEntry,
    add_page_numbers,
    build_toc_tree,
    finish_toc_slide,
    wire_internal_links,
)

__all__ = [
    "TocEntry",
    "add_page_numbers",
    "build_toc_tree",
    "finish_toc_slide",
    "wire_internal_links",
    "write_html_book",
    "write_pptx_book",
]
