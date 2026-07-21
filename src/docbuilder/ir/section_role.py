"""Infer the semantic role of a recipe section from its heading text/style.

Synonym lists (post accent-fold):

- ``ingredients``: "ingredients", "ingredient"
- ``steps``: "steps", "step", "method", "preparation", "instructions", "etapes", "etape"
- ``notes``: "notes", "note", "remarques", "remarque"

Style-name aliases (case-insensitive, accent-insensitive):

- "titre 1" / "heading 1" → heading_1
- "titre" / "title" → title
- "heading 2" → heading_2
- outline level 0 → title
- outline level 1 → heading_1
- outline level 2 → heading_2

Any non-match falls through to ``body``.
"""

import unicodedata
from typing import Literal

Role = Literal["title", "heading_1", "heading_2", "ingredients", "steps", "notes", "body"]

_STYLE_ALIASES: dict[str, Role] = {
    "titre 1": "heading_1",
    "heading 1": "heading_1",
    "titre": "title",
    "title": "title",
    "heading 2": "heading_2",
}

_TEXT_SYNONYMS: dict[Role, list[str]] = {
    "ingredients": ["ingredients", "ingredient"],
    "steps": [
        "steps",
        "step",
        "method",
        "methode",
        "preparation",
        "instructions",
        "etapes",
        "etape",
    ],
    "notes": ["notes", "note", "remarques", "remarque"],
}


def fold_accent(text: str) -> str:
    """Return a lower-case, accent-folded version of ``text``."""
    normalized = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in normalized if not unicodedata.combining(c))
    return stripped.casefold()


def _normalize(text: str) -> str:
    """Strip whitespace and apply accent folding."""
    return fold_accent(text.strip())


def infer_role(text: str, style_name: str | None, outline_level: int | None) -> Role:
    """Infer the semantic role of a paragraph/heading.

    Priority:
    1. Accent-folded full-text synonym match (section headings such as
       "Ingrédients" or "Préparation" override generic style names).
    2. Recognized paragraph style name alias.
    3. Outline level fallback.
    4. Default to ``body``.
    """
    # Text synonym match first so that section headings are recognized even
    # when the source document styles them with a generic "Title" style.
    normalized = _normalize(text)
    for role, synonyms in _TEXT_SYNONYMS.items():
        if normalized in synonyms:
            return role

    # Style name aliases.
    if style_name:
        style_key = fold_accent(style_name)
        if style_key in _STYLE_ALIASES:
            return _STYLE_ALIASES[style_key]

    # Outline level fallback.
    if outline_level is not None:
        if outline_level == 0:
            return "title"
        if outline_level == 1:
            return "heading_1"
        if outline_level == 2:
            return "heading_2"

    return "body"
