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

import re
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


# Characters that may follow the leading section word (e.g. "Ingrédients :",
# "Ingrédients du gâteau", "Préparation - la sauce").
_LEADING_SPLIT = re.compile(r"[\s:,;!.?\-–—(]+")


def _leading_token(normalized: str) -> str:
    """Return the first word of already-folded ``normalized`` text."""
    return re.split(_LEADING_SPLIT, normalized, maxsplit=1)[0].strip()


# Source-attribution headings ("RECETTE DE CAROLE", ...). Recognized
# case-insensitively on accent-folded text; the simple template treats these
# as the recipe subtitle instead of a heading. "recette d'" covers the elided
# French contraction ("RECETTE D'ÉDOUARD" for "recette de Édouard").
_ATTRIBUTION_PREFIXES = (
    "recette de",
    "recette d'",
    "recette cree",
    "recette creee",
    "recette inspiree de",
    "recette faite par",
    "recette par",
)


def is_source_attribution(text: str | None) -> bool:
    """True when ``text`` is a source-attribution line ("RECETTE DE ...").

    Case- and accent-insensitive, matching the convention used when the
    simple template renders the recipe subtitle. Typographic apostrophes
    are folded to a straight one so elided names ("RECETTE D'EDOUARD")
    match whatever apostrophe style the source used.
    """
    if not text:
        return False
    normalized = fold_accent(text.strip()).lower()
    normalized = normalized.replace("’", "'").replace("‘", "'")
    return any(normalized.startswith(prefix) for prefix in _ATTRIBUTION_PREFIXES)


# Loose provenance matcher beyond the strict attribution prefixes: these
# lines may be typed in the title style with variants the prefix list
# misses ("RECETTE D'ÉDOUARD") — any leading "RECETTE" word marks a short
# provenance line too.
_PROVENANCE_MAX_CHARS = 40


def is_provenance_line(text: str | None) -> bool:
    """True when ``text`` is a provenance line ("RECETTE ...").

    Strict attribution prefixes, plus any short line starting with the
    word ``recette`` (covers variants like "RECETTE DE GUILLAUME" typed
    in the title style).
    """
    if not text:
        return False
    stripped = text.strip()
    if not stripped:
        return False
    if is_source_attribution(stripped):
        return True
    folded = fold_accent(stripped)
    return folded.startswith("recette") and len(stripped) < _PROVENANCE_MAX_CHARS


# Standalone "PARTIE 1" / "PARTIE 2" lines: titles of sub-lists inside one
# ingredients section. "Pain blanc maison" splits its ingredients into two
# titled parts, which the source sets side by side in one two-column
# continuous section — matched on accent-folded text like every other
# heading in this module.
_PART_HEADING_RE = re.compile(r"^partie\s*\d+$")


def is_ingredient_part_heading(text: str | None) -> bool:
    """True when ``text`` is a standalone "PARTIE n" ingredient sub-list title.

    A "PARTIE n" line starts an ingredient group the same way an
    "Ingrédients …" heading does, but matches nothing in
    :func:`infer_role` (its leading token "partie" is not a section
    synonym), so without this matcher the group splitter would treat the
    line as body text — fusing "PARTIE 2" into the previous list item and
    dropping "PARTIE 1" from the rendered lists.
    """
    if not text:
        return False
    return bool(_PART_HEADING_RE.match(_normalize(text)))


# Style-name aliases (accent-folded) that mark a heading paragraph — the
# same set ``section_role._STYLE_ALIASES`` carries plus the bare
# "titre"/"title" word a group heading may be typed with.
_HEADING_STYLE_ALIASES: set[str] = {"titre 1", "heading 1", "titre", "title", "heading 2"}


def is_ingredient_group_heading(text: str, style_name: str | None) -> bool:
    """True when a text block starts a new ingredient group.

    Three heading shapes: a text block that reads as a section heading
    ("Ingrédients Gâteau" — :func:`infer_role`), a standalone "PARTIE n"
    sub-list title (:func:`is_ingredient_part_heading`), which carries no
    section keyword of its own, and a Heading-styled section heading the
    parser re-routed into the ingredients bucket ("Version Oncle Jacques"
    in "Galettes Sarrasin") — its text matches no synonym, but its style
    says heading.
    """
    if infer_role(text, None, None) != "body" or is_ingredient_part_heading(text):
        return True
    return bool(style_name) and fold_accent(style_name) in _HEADING_STYLE_ALIASES


def contains_provenance_line(text: str | None) -> bool:
    """True when any soft-break-separated line of ``text`` is provenance.

    One-paragraph headers type the title pieces, the provenance line and
    the anecdote into a single Title-styled paragraph with ``<w:br/>``
    soft breaks, which surface as ``\\n`` inside block runs. Detecting a
    provenance line there lets title-piece merging and the header
    grouping stop treating later lines as title content.
    """
    if not text:
        return False
    return any(is_provenance_line(line) for line in text.split("\n"))


def infer_role(text: str, style_name: str | None, outline_level: int | None) -> Role:
    """Infer the semantic role of a paragraph/heading.

    Priority:
    1. Accent-folded full-text synonym match (section headings such as
       "Ingrédients" or "Préparation" override generic style names).
    2. Accent-folded leading-word match: headings like "Ingrédients de la
       salade" or "Préparation de la sauce" count as the matching section.
    3. Recognized paragraph style name alias.
    4. Outline level fallback.
    5. Default to ``body``.
    """
    # Text synonym match first so that section headings are recognized even
    # when the source document styles them with a generic "Title" style.
    normalized = _normalize(text)
    for role, synonyms in _TEXT_SYNONYMS.items():
        if normalized in synonyms:
            return role

    # Leading-word match for compound section headings.
    token = _leading_token(normalized)
    if token:
        for role, synonyms in _TEXT_SYNONYMS.items():
            if token in synonyms:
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
