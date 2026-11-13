"""Parse a .docx file into the DocBuilder Recipe IR."""

import logging
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from docx import Document
from docx.document import Document as _Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from lxml import etree  # type: ignore[import-untyped]

from docbuilder.config import (
    Config,
    ItemSpacingConfig,
    resolve_item_spacing,
    resolve_notes_spacing,
)
from docbuilder.ingest.book_tree import RecipeStub
from docbuilder.ir.font_remap import remap_block_fonts
from docbuilder.ir.images import extract_images
from docbuilder.ir.models import Alignment, Block, Image, Recipe, SourcePage, TextRun
from docbuilder.ir.section_role import (
    Role,
    contains_provenance_line,
    infer_role,
    is_ingredient_group_heading,
    is_provenance_line,
    is_source_attribution,
)

_SECTION_LIMIT: set[Role] = {"ingredients", "steps", "notes", "heading_1", "heading_2"}
_TITLE_EXPLICIT_PT = 28.0  # Word's Title-style default size

# Canonical title spacing applied when ``config.templates.title_spacing``
# is enabled: the corpus Title-style values (w:before="100" twips,
# w:line="240" auto) that the dominant source pattern already carries.
# This keeps every title in the book on the same baseline regardless of
# how its source file was authored ("Potage exotique aux carottes"
# carries direct spacing before=0/line=1.15 where siblings inherit
# Title's 5pt/1.0).
_TITLE_SPACE_BEFORE_PT = 5.0
_TITLE_LINE_SPACING = 1.0

# Canonical list-item spacing applied by ``config.templates.ingredient_spacing``
# / ``steps_spacing`` ("normalize", or a custom {gap_pt, line_spacing} table):
# the corpus's uniform list look ("Fèves au lard" — every item explicitly
# zeroes before/after and carries the document default 1.15 line spacing),
# with both values customizable per role in the config (see
# ``ItemSpacingConfig``). Source files mix items that zero their spacing
# with siblings that inherit the document default (6pt before), so the
# gaps inside one list vary item to item; normalizing in the IR makes the
# gaps identical for the PPTX, the HTML preview, and the split/height
# estimators alike. The first item of each run keeps its source
# space-before (the gap below the section heading stays whatever the
# source carries).

# A trailing "(2 pages)"-style page-count marker in the title. It is layout
# metadata, not display text: parsed into ``Recipe.page_hint`` and stripped
# from the title everywhere (same noise the INDEX matcher already ignores).
_PAGE_HINT_RE = re.compile(r"\((\d+)\s*pages?\)\s*$", re.IGNORECASE)


def _strip_page_hint(text: str) -> tuple[str, int | None]:
    """Split a trailing "(N pages)" marker off ``text``.

    Returns ``(remainder, page_count)``; ``page_count`` is None when no
    trailing marker exists. The remainder keeps everything before the
    marker, with trailing separators trimmed.
    """
    match = _PAGE_HINT_RE.search(text)
    if match is None:
        return text, None
    remainder = text[: match.start()].rstrip(" \u00a0\t-–—:,·")
    return remainder, int(match.group(1))


def _strip_page_hint_from_block(block: Block) -> Block:
    """Remove the trailing page marker from a title block's runs and text.

    The marker occupies the tail of the concatenated run texts; runs are
    truncated back to the kept prefix so the slide/HTML header no longer
    displays it. Blocks without the marker are returned untouched.
    """
    combined = "".join(run.text for run in block.runs) if block.runs else block.text
    stripped, hint = _strip_page_hint(combined)
    if hint is None or stripped == combined:
        return block
    if not block.runs:
        return block.model_copy(update={"text": stripped})
    new_runs: list[TextRun] = []
    remaining = len(stripped)
    for run in block.runs:
        if remaining <= 0:
            break
        new_runs.append(run.model_copy(update={"text": run.text[:remaining]}))
        remaining -= len(run.text)
    return block.model_copy(update={"text": stripped, "runs": new_runs})


logger = logging.getLogger("docbuilder")

# OOXML "off" values for toggle properties like w:b / w:i.
_OFF_VALUES = {"0", "false", "none"}

# Map Word theme-color names to DrawingML clrScheme slot names.
_THEME_COLOR_MAP = {
    "dark1": "dk1",
    "text1": "dk1",
    "light1": "lt1",
    "background1": "lt1",
    "dark2": "dk2",
    "text2": "dk2",
    "light2": "lt2",
    "background2": "lt2",
    **{f"accent{i}": f"accent{i}" for i in range(1, 7)},
    "hyperlink": "hlink",
    "followedHyperlink": "folHlink",
}

# Map w:jc values to IR alignment values.
_JC_MAP: dict[str, Alignment] = {
    "left": "left",
    "start": "left",
    "center": "center",
    "right": "right",
    "end": "right",
    "both": "justify",
}


def _style_name(paragraph: Paragraph) -> str | None:
    try:
        return paragraph.style.name if paragraph.style else None
    except Exception:
        return None


def _outline_level(paragraph: Paragraph) -> int | None:
    """Read outline level from paragraph properties if present."""
    pPr = paragraph._element.pPr
    if pPr is None:
        return None
    outline = pPr.find(qn("w:outlineLvl"))
    if outline is None:
        return None
    val = outline.get(qn("w:val"))
    if val is None:
        return None
    try:
        return int(val)
    except ValueError:
        return None


_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _find(element: Any, path: str) -> Any:
    """Namespace-safe child lookup for a slash-separated tag path.

    Tags may be qualified (``w:rPr``) or bare local names in the Word
    namespace (``docDefaults/pPrDefault/pPr``).
    """
    if element is None:
        return None
    node = element
    for tag in path.split("/"):
        qualified = qn(tag) if ":" in tag else f"{{{_W_NS}}}{tag}"
        node = node.find(qualified)
    return node


class _FormatResolver:
    """Resolve effective run and paragraph formatting from a .docx document.

    Word documents rarely carry formatting directly on runs or paragraphs;
    the visible look usually comes from character/paragraph styles, their
    based-on inheritance chains, document defaults (docDefaults), or theme
    references. This resolver walks every layer so the IR captures what the
    document actually looks like, not just its direct formatting.
    """

    _A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

    def __init__(self, doc: Any) -> None:
        self._doc = doc
        self._theme_fonts: dict[str, str] = {}
        self._theme_colors: dict[str, str] = {}
        self._load_theme()
        styles_el = doc.styles.element
        self._default_rPr = _find(styles_el, "docDefaults/rPrDefault/rPr")
        self._default_pPr = _find(styles_el, "docDefaults/pPrDefault/pPr")

    # -- theme ------------------------------------------------------------

    def _load_theme(self) -> None:
        """Load major/minor fonts and the color scheme from theme1.xml."""
        theme_blob: bytes | None = None
        try:
            for part in self._doc.part.package.parts:
                name = str(part.partname)
                if name.endswith(("theme1.xml", "theme.xml")):
                    theme_blob = part.blob
                    break
        except Exception:
            return
        if not theme_blob:
            return
        try:
            root = etree.fromstring(theme_blob)
        except Exception:
            return

        def _local(tag: str) -> str:
            return f"{{{self._A_NS}}}{tag}"

        for scheme in root.iter(_local("fontScheme")):
            for kind in ("majorFont", "minorFont"):
                fonts = scheme.find(_local(kind))
                if fonts is None:
                    continue
                latin = fonts.find(_local("latin"))
                if latin is not None and latin.get("typeface"):
                    self._theme_fonts[kind] = latin.get("typeface")
            break

        for scheme in root.iter(_local("clrScheme")):
            for slot in scheme:
                tag = etree.QName(slot).localname
                srgb = slot.find(_local("srgbClr"))
                if srgb is not None and srgb.get("val"):
                    self._theme_colors[tag] = f"#{srgb.get('val')}"
                    continue
                sysclr = slot.find(_local("sysClr"))
                if sysclr is not None and sysclr.get("lastClr"):
                    self._theme_colors[tag] = f"#{sysclr.get('lastClr')}"
            break

    def _theme_font(self, kind: str) -> str | None:
        """Resolve an rFonts theme reference (e.g. majorHAnsi) to a typeface."""
        base = kind[:-4] if kind.lower().endswith(("hansi", "eastasia", "bidi")) else kind
        # majorHAnsi/minorHAnsi/... -> majorFont/minorFont scheme entries.
        key = "majorFont" if base.lower() == "major" else "minorFont"
        return self._theme_fonts.get(key)

    def _theme_color(self, name: str) -> str | None:
        slot = _THEME_COLOR_MAP.get(name)
        if slot is None:
            return None
        return self._theme_colors.get(slot)

    # -- style chains -----------------------------------------------------

    def _style_chain(self, style: Any) -> Iterator[Any]:
        """Yield style elements following the based-on chain (cycle-safe)."""
        seen: set[int] = set()
        current = style
        while current is not None:
            element = getattr(current, "element", None)
            if element is None or id(element) in seen:
                break
            seen.add(id(element))
            yield element
            try:
                current = current.base_style
            except Exception:
                break

    def _paragraph_style_chain(self, paragraph: Paragraph) -> list[Any]:
        try:
            style = paragraph.style
        except Exception:
            return []
        return list(self._style_chain(style))

    # -- run properties ---------------------------------------------------

    def _rpr_props(self, rPr: Any) -> dict[str, Any]:
        """Extract present formatting properties from a single w:rPr element."""
        props: dict[str, Any] = {}
        if rPr is None:
            return props

        rFonts = rPr.find(qn("w:rFonts"))
        if rFonts is not None:
            name = rFonts.get(qn("w:ascii")) or rFonts.get(qn("w:hAnsi"))
            if not name:
                theme_kind = rFonts.get(qn("w:asciiTheme")) or rFonts.get(qn("w:hAnsiTheme"))
                if theme_kind:
                    name = self._theme_font(theme_kind)
            if name:
                props["font_name"] = name

        sz = rPr.find(qn("w:sz"))
        if sz is not None and sz.get(qn("w:val")):
            try:
                props["font_size_pt"] = int(sz.get(qn("w:val"))) / 2.0
            except ValueError:
                pass

        color = rPr.find(qn("w:color"))
        if color is not None:
            theme_name = color.get(qn("w:themeColor"))
            value = color.get(qn("w:val"))
            resolved = self._theme_color(theme_name) if theme_name else None
            if not resolved and value and value not in {"auto"}:
                resolved = f"#{value}"
            if resolved:
                props["color"] = resolved

        for tag, key in ((qn("w:b"), "bold"), (qn("w:i"), "italic")):
            toggle = rPr.find(tag)
            if toggle is not None:
                val = toggle.get(qn("w:val"))
                props[key] = val is None or val not in _OFF_VALUES

        underline = rPr.find(qn("w:u"))
        if underline is not None:
            val = underline.get(qn("w:val"))
            props["underline"] = val is None or val not in _OFF_VALUES

        vert_align = rPr.find(qn("w:vertAlign"))
        if vert_align is not None:
            val = vert_align.get(qn("w:val"))
            if val in ("superscript", "subscript"):
                props["vert_align"] = val

        return props

    def effective_run_props(self, run: Any, paragraph: Paragraph) -> dict[str, Any]:
        """Resolve the formatting a run effectively renders with.

        Merge order (most specific first): direct run rPr, run character
        style chain, paragraph style chain, docDefaults.
        """
        chain: list[Any] = [run._element.rPr]
        try:
            char_style = run.style
        except Exception:
            char_style = None
        for element in self._style_chain(char_style):
            chain.append(_find(element, "rPr"))
        for element in self._paragraph_style_chain(paragraph):
            chain.append(_find(element, "rPr"))
        chain.append(self._default_rPr)

        merged: dict[str, Any] = {}
        for rPr in chain:
            for key, value in self._rpr_props(rPr).items():
                merged.setdefault(key, value)
        return merged

    # -- paragraph properties ----------------------------------------------

    def _ppr_props(self, pPr: Any) -> dict[str, Any]:
        """Extract alignment/spacing properties present on a w:pPr element."""
        props: dict[str, Any] = {}
        if pPr is None:
            return props

        jc = pPr.find(qn("w:jc"))
        if jc is not None and jc.get(qn("w:val")):
            alignment = _JC_MAP.get(jc.get(qn("w:val")))
            if alignment:
                props["alignment"] = alignment

        spacing = pPr.find(qn("w:spacing"))
        if spacing is not None:
            for attr, key in (("before", "space_before_pt"), ("after", "space_after_pt")):
                raw = spacing.get(qn(f"w:{attr}"))
                if raw is not None:
                    try:
                        props[key] = int(raw) / 20.0
                    except ValueError:
                        pass
            line = spacing.get(qn("w:line"))
            rule = spacing.get(qn("w:lineRule"))
            if line is not None:
                try:
                    value = int(line)
                except ValueError:
                    value = -1
                if value >= 0:
                    if rule in {"exact", "atLeast"}:
                        props["line_spacing_exact_pt"] = value / 20.0
                    else:
                        # auto: 240 units = single line spacing.
                        props["line_spacing"] = round(value / 240.0, 3)

        return props

    def effective_paragraph_props(self, paragraph: Paragraph) -> dict[str, Any]:
        """Resolve the paragraph-level formatting (most specific first)."""
        chain: list[Any] = [paragraph._element.pPr]
        for element in self._paragraph_style_chain(paragraph):
            chain.append(_find(element, "pPr"))
        chain.append(self._default_pPr)

        merged: dict[str, Any] = {}
        for pPr in chain:
            for key, value in self._ppr_props(pPr).items():
                merged.setdefault(key, value)
        return merged


def _runs(paragraph: Paragraph, resolver: _FormatResolver) -> list[TextRun]:
    """Build TextRuns carrying the *effective* formatting of each source run."""
    runs: list[TextRun] = []
    for run in paragraph.runs:
        props = resolver.effective_run_props(run, paragraph)
        runs.append(
            TextRun(
                text=run.text,
                bold=bool(props.get("bold", False)),
                italic=bool(props.get("italic", False)),
                underline=bool(props.get("underline", False)),
                font_name=props.get("font_name"),
                font_size_pt=props.get("font_size_pt"),
                color=props.get("color"),
                vert_align=props.get("vert_align"),
            )
        )
    return runs


def _source_page_geometry(doc: _Document) -> SourcePage | None:
    """Page size + margins of the section with the largest flow area.

    Marked "(N pages)" recipes were laid out by Word on this page, so the
    split planner uses it to reproduce the original page turns. Sections
    with unreadable page geometry (sources occasionally carry malformed
    margin values) are skipped; returns None when none is usable.
    """

    def _inches(length: object) -> float:
        """python-docx Length (EMU int subclass) → inches, bypassing the
        XML value re-parsing that chokes on malformed sources."""
        emu = int(length) if length is not None else 0  # type: ignore[call-overload]
        return emu / 914400.0

    best: tuple[float, SourcePage] | None = None
    for section in doc.sections:
        try:
            width = _inches(section.page_width)
            height = _inches(section.page_height)
            if width <= 1.0 or height <= 1.0:
                continue
            top = _inches(section.top_margin)
            bottom = _inches(section.bottom_margin)
            left = _inches(section.left_margin)
            right = _inches(section.right_margin)
        except (AttributeError, TypeError, ValueError):
            continue
        candidate = SourcePage(
            page_w_in=width,
            page_h_in=height,
            top_in=top,
            bottom_in=bottom,
            left_in=left,
            right_in=right,
        )
        area = candidate.usable_width_in * candidate.usable_height_in
        if best is None or area > best[0]:
            best = (area, candidate)
    return best[1] if best is not None else None


def _parse_numbering_refs(blob: bytes) -> dict[str, str]:
    """Parse numbering.xml into ``{numId: effective identity}`` mappings."""
    try:
        root = etree.fromstring(blob)
    except Exception:
        return {}
    refs: dict[str, str] = {}
    for num in root.findall(f"{{{_W_NS}}}num"):
        num_id = num.get(f"{{{_W_NS}}}numId")
        abstract = num.find(f"{{{_W_NS}}}abstractNumId")
        if num_id is None or abstract is None:
            continue
        identity = f"abs:{abstract.get(f'{{{_W_NS}}}val')}"
        for override in num.findall(f"{{{_W_NS}}}lvlOverride/{{{_W_NS}}}startOverride"):
            # A startOverride gives this num a counter of its own.
            identity = f"num:{num_id}"
            break
        refs[num_id] = identity
    return refs


def _effective_numbering_refs(doc: Any) -> dict[str, str]:
    """Map ``w:numId`` values to their effective numbering identity.

    Word keeps one ordered-list counter per ``w:abstractNum``: two ``w:num``
    entries referencing the same abstract (what Word produces when auto-
    numbered lists share the "List Number" machinery) keep counting
    together across the document. A ``w:startOverride`` on the num's level
    begins a fresh counter instead. The identity returned — the abstract id,
    or the numId itself when restart-overridden — is what renderers compare
    to continue or restart the step numbering 1:1 with the source.
    """
    blob: bytes | None = None
    try:
        for part in doc.part.package.parts:
            if str(part.partname).endswith("numbering.xml"):
                blob = part.blob
                break
    except Exception:
        return {}
    return _parse_numbering_refs(blob) if blob else {}


def _list_kind(
    paragraph: Paragraph, numbering_refs: dict[str, str] | None = None
) -> tuple[bool, bool, str | None]:
    """Best-effort list detection: (is_list, is_ordered, numbering_ref)."""
    pPr = paragraph._element.pPr
    name = _style_name(paragraph)
    style_lower = name.lower() if name else ""

    if pPr is not None and pPr.find(qn("w:numPr")) is not None:
        # Numbered lists usually use style names like "List Number".
        is_ordered = style_lower.startswith("list number")
        # The paragraph's own w:numPr carries the source list's numId.
        num_id: str | None = None
        try:
            num_ids = paragraph._element.xpath("w:pPr/w:numPr/w:numId")
            if num_ids:
                num_id = num_ids[0].get(qn("w:val"))
        except Exception:
            num_id = None
        if num_id is None:
            return True, is_ordered, None
        ref = (numbering_refs or {}).get(num_id, f"num:{num_id}")
        return True, is_ordered, ref

    if style_lower.startswith("list number"):
        return True, True, None
    if style_lower.startswith("list bullet"):
        return True, False, None

    return False, False, None


def _page_break_before(paragraph: Paragraph) -> bool:
    """Explicit "page break before" paragraph property."""
    try:
        return bool(paragraph.paragraph_format.page_break_before)
    except (AttributeError, TypeError, ValueError):
        return False


def _has_page_break_run(paragraph: Paragraph) -> bool:
    """A hard page-break run inside the paragraph (Word's Ctrl+Enter)."""
    try:
        return bool(paragraph._element.xpath('./w:r/w:br[@w:type="page"]'))
    except (AttributeError, TypeError, ValueError):
        return False


_PAGE_TURNING_SECTION_TYPES = {"nextPage", "evenPage", "oddPage"}


def _section_starts_fresh_page(sect_pr: Any) -> bool:
    """Does the section ended by ``sect_pr`` begin on a fresh page?

    OOXML records how a section BEGINS in the sectPr that ends it: an
    explicit ``w:type`` of nextPage/evenPage/oddPage paginates, a missing
    ``w:type`` means Word's nextPage default, and ``continuous`` re-flows
    on the same page (the corpus's two-column ingredient sections).
    """
    try:
        types = sect_pr.xpath("./w:type/@w:val")
        val = types[0] if types else "nextPage"
        return val in _PAGE_TURNING_SECTION_TYPES
    except (AttributeError, TypeError, ValueError, IndexError):
        return False


def _section_turns(doc: _Document) -> dict[Any, bool]:
    """Map each sectPr-carrying paragraph to "the page turns right after it".

    A section's start type lives in the sectPr that ENDS that section, so
    the break at paragraph P (which ends section S) turns the page only
    where the FOLLOWING section begins: the next sectPr in document order
    — the one ending S+1, or the body-level one when S is the last
    inline-bounded section — must start S+1 on a fresh page. Word
    paginates the source this way, which is why a re-flow's
    nextPage-default header-section boundary does NOT turn the page when
    the section that follows (the two-column ingredient flow) is
    explicitly continuous.
    """
    inline: list[tuple[Any, Any]] = []
    for paragraph in doc.paragraphs:
        p_pr = paragraph._element.find(qn("w:pPr"))
        sect = p_pr.find(qn("w:sectPr")) if p_pr is not None else None
        if sect is not None:
            inline.append((paragraph._element, sect))
    if not inline:
        return {}
    final = doc.element.body.find(qn("w:sectPr"))
    ordered = [sect for _, sect in inline] + ([final] if final is not None else [])
    turns: dict[Any, bool] = {}
    for i, (element, _) in enumerate(inline):
        following = ordered[i + 1] if i + 1 < len(ordered) else None
        if following is not None and _section_starts_fresh_page(following):
            turns[element] = True
    return turns


def _section_columns(sect_pr: Any) -> int:
    """How many columns the section ended by ``sect_pr`` flows in.

    OOXML records the count in ``w:cols/@w:num``; when Word omitted the
    attribute (columns implied by ``w:col`` children alone) the child
    count is the count. Anything unreadable falls back to one column.
    """
    try:
        cols = sect_pr.find(qn("w:cols"))
        if cols is None:
            return 1
        num = cols.get(qn("w:num"))
        if num:
            return int(num)
        return max(1, len(cols.findall(qn("w:col"))))
    except (AttributeError, TypeError, ValueError):
        return 1


def _paragraph_sections(doc: _Document) -> list[tuple[int, int]]:
    """``(section index, column count)`` per paragraph, in document order.

    A section's properties live in the sectPr that ENDS it: paragraphs up
    through the first inline sectPr belong to section 0 (columns from that
    sectPr), the next run of paragraphs to section 1, and the tail after
    the last inline sectPr to the body-level final section. The corpus's
    two-column ingredient sections are exactly such an inline
    ``continuous`` sectPr, so this is where the parser can see which
    blocks the source set in columns.
    """
    boundaries: list[Any] = []
    for paragraph in doc.paragraphs:
        p_pr = paragraph._element.find(qn("w:pPr"))
        boundaries.append(p_pr.find(qn("w:sectPr")) if p_pr is not None else None)
    final = doc.element.body.find(qn("w:sectPr"))
    ordered = [sect for sect in boundaries if sect is not None] + (
        [final] if final is not None else []
    )
    metas: list[tuple[int, int]] = []
    section_idx = 0
    for i, sect in enumerate(boundaries):
        if sect is not None:
            metas.append((section_idx, _section_columns(sect)))
            section_idx += 1
        else:
            # Tail paragraphs after the last inline sectPr flow in the
            # body-level final section (its columns, or one column when
            # the document carries no sectPr at all).
            if ordered:
                tail = ordered[min(section_idx, len(ordered) - 1)]
                metas.append((section_idx, _section_columns(tail)))
            else:
                metas.append((section_idx, 1))
    return metas


def _blocks_from_tables(doc: Any) -> list[Block]:
    """Degrade every table cell to a plain text body block (D-14)."""
    blocks: list[Block] = []
    total_cells = 0
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                total_cells += 1
                text = cell.text
                blocks.append(
                    Block(
                        kind="text",
                        role="body",
                        text=text,
                        runs=[TextRun(text=text)],
                    )
                )
    if total_cells:
        logger.info("table degraded to text: %d tables, %d cells", len(doc.tables), total_cells)
    return blocks


def _title_piece_indices(
    blocks: list[Block], title_index: int, zone_end: int, size_pieces: list[int]
) -> list[int]:
    """Collect the block indices that make up the displayed title.

    Two sources of split titles: same-size run-continuation lines already
    joined for ``recipe.title`` (``size_pieces``), and consecutive Title-
    styled paragraphs the source wrapped into (style-derived). Adjacent
    title-styled runs in the corpus are always wraps (attribution lines are
    demoted to body before the scan), so plain contiguity of non-empty
    title-role text blocks is the merge trigger; anything else (blank line,
    other role, section heading) stops it.
    """
    if len(size_pieces) > 1:
        return _stop_after_provenance(list(size_pieces), blocks)
    indices = [title_index]
    for i in range(title_index + 1, zone_end):
        right = blocks[i]
        if right.kind != "text" or not right.text.strip() or right.role != "title":
            break
        # A provenance line merged so far means later title-styled
        # paragraphs are the anecdote/note, never title pieces: merging
        # one would glue the anecdote onto the provenance line (space
        # boundary), which also hides it from provenance detection.
        if contains_provenance_line(blocks[indices[-1]].text):
            break
        # A provenance line itself is never a title piece ("RECETTE
        # MARGUERITE" typed in the title style escapes the strict
        # attribution prefixes, so the demotion pass skips it).
        if is_provenance_line(right.text):
            break
        indices.append(i)
    return indices


def _stop_after_provenance(indices: list[int], blocks: list[Block]) -> list[int]:
    """Trim piece indices so none follows a provenance-holding piece.

    Applied to size-derived piece lists too: a piece that carries (or is)
    a provenance line ends the title; the pieces after it are the
    anecdote/note typed in title style, not title content.
    """
    kept: list[int] = []
    for index in indices:
        kept.append(index)
        if contains_provenance_line(blocks[index].text):
            break
    return kept


def _merge_title_blocks(blocks: list[Block], indices: list[int]) -> None:
    """Merge consecutive title blocks into one, keeping every run.

    The pieces' runs concatenate in order (piece boundaries carry the wrap
    space), so the rendered h1/paragraph flows the pieces together. When a
    boundary lost its space in the source ("carottes et aux" / "tomates"),
    one is supplied at the start of the next piece's first run. The merged
    block keeps the first piece's paragraph formatting; spacing is
    normalized afterwards by ``_normalize_title_spacing``.
    """
    first = blocks[indices[0]]
    runs: list[TextRun] = []
    merged_text = ""
    for position, i in enumerate(indices):
        piece = blocks[i]
        piece_runs = list(piece.runs)
        if (
            position
            and merged_text == merged_text.rstrip()
            and (piece_runs and piece_runs[0].text.lstrip() == piece_runs[0].text)
        ):
            piece_runs[0] = piece_runs[0].model_copy(update={"text": f" {piece_runs[0].text}"})
        runs.extend(piece_runs)
        merged_text = "".join(run.text for run in runs)
    blocks[indices[0]] = Block(
        kind="text",
        role="title",
        text=merged_text,
        runs=runs,
        style_name=first.style_name,
        alignment=first.alignment,
        space_before_pt=first.space_before_pt,
        space_after_pt=first.space_after_pt,
        line_spacing=first.line_spacing,
        line_spacing_exact_pt=first.line_spacing_exact_pt,
        page_break_before=first.page_break_before,
    )
    for idx in reversed(indices[1:]):
        del blocks[idx]


def _normalize_title_spacing(blocks: list[Block], indices: list[int]) -> None:
    """Normalize the title blocks' paragraph spacing to the canonical values.

    Applied in place to the blocks whose indices make up the recipe title
    (the promoted block and any same-size following pieces). Only paragraph
    spacing is touched — runs, text and geometry stay faithful to the
    source.
    """
    for idx in indices:
        block = blocks[idx]
        blocks[idx] = block.model_copy(
            update={
                "space_before_pt": _TITLE_SPACE_BEFORE_PT,
                "line_spacing": _TITLE_LINE_SPACING,
                "line_spacing_exact_pt": None,
            }
        )


def _title_spacing_applies(config: Config | None, recipe_id: str) -> bool:
    """Resolve the per-recipe title-spacing policy from the config."""
    if config is None:
        return False
    policy = config.templates.title_spacing
    if policy == "all":
        return True
    if policy == "allowlist":
        return recipe_id in config.templates.title_spacing_recipes
    return False


def _normalize_list_item_spacing(
    blocks: list[Block], policies: dict[str, ItemSpacingConfig | None]
) -> None:
    """Normalize the spacing of list-item runs to the canonical values.

    Applied in place to runs of consecutive ``kind == "list"`` blocks
    sharing one role (``ingredients`` or ``steps``, per ``policies``):
    every item of a configured run (``None`` = "off" keeps the source's
    own spacing) gets the canonical gaps and line spacing — ``gap_pt``
    on the item's space-after (so the visual gap between consecutive
    items is exactly ``gap_pt``), 0pt space-before on the follow-up
    items, and ``line_spacing`` — so the vertical rhythm is uniform
    regardless of what the source's mix of explicit and inherited
    spacing produced. Only each run's first item keeps its source
    ``space_before_pt`` — it is the gap below the section heading, not
    a between-items gap. Runs, text and geometry stay faithful to the
    source.

    The run mirrors the render-side grouping semantics: same-role text
    blocks that are blank lines or continuation fragments don't split the
    flow (the render skips the blanks and fuses the fragments into the
    preceding list item), while an ingredient group heading does.
    """
    run: list[int] = []

    def flush() -> None:
        canonical = policies.get(blocks[run[0]].role) if run else None
        if canonical is not None:
            for position, idx in enumerate(run):
                update: dict[str, Any] = {
                    "space_before_pt": 0.0,
                    "space_after_pt": canonical.gap_pt,
                    "line_spacing": canonical.line_spacing,
                    "line_spacing_exact_pt": None,
                }
                if position == 0:
                    # The run's first item keeps its source gap below the
                    # section heading.
                    del update["space_before_pt"]
                blocks[idx] = blocks[idx].model_copy(update=update)
        run.clear()

    for idx, block in enumerate(blocks):
        if run:
            flow_role = blocks[run[0]].role
            if block.kind == "list" and block.role == flow_role:
                run.append(idx)
                continue
            if (
                block.kind == "text"
                and block.role == flow_role
                and not is_ingredient_group_heading(block.text, block.style_name)
            ):
                # Blank line or continuation fragment: invisible in the
                # render (skipped / fused into the preceding item).
                continue
        flush()
        if block.kind == "list" and block.role in policies:
            run.append(idx)
    flush()


def _normalize_notes_section_spacing(
    blocks: list[Block], canonical: ItemSpacingConfig | None
) -> None:
    """Insert the canonical gap above each trailing notes section.

    The parser routes unrecognized Heading-styled sections after the main
    recipe sections ("Bagatelle", "Astuces", "Trucs & astuces") into the
    ``notes`` role, and the renderers place that section right below the
    preparation steps with whatever spacing the source .docx carries —
    usually nearly nothing. Applied in place to the first rendered block
    of every notes section that follows an ``ingredients``/``steps``
    section, setting its ``space_before_pt`` to the canonical gap so the
    visual gap between the last preparation step (or the previous
    trailing section) and the section is exactly ``gap_pt`` — for the
    PPTX (paragraph space-before), the HTML preview (margin-top) and the
    split/height estimators alike.

    A notes section starts at the first rendered block of a notes run,
    and restarts at every Heading-styled block inside the flow — two
    consecutive trailing sections ("Bagatelle" then "Astuces") each ride
    the previous one's prose, so each of their headings carries the gap.
    Pre-section notes (header anecdotes) and notes-only recipes keep
    their source spacing; ``None`` ("off") leaves everything faithful.
    Runs, text and the rest of the spacing stay faithful to the source.
    """
    if canonical is None:
        return
    seen_section = False
    in_notes_run = False
    for idx, block in enumerate(blocks):
        if block.role in ("ingredients", "steps"):
            seen_section = True
        if block.role != "notes" or not seen_section:
            in_notes_run = False
            continue
        if block.kind == "image" or _block_is_empty_text(block):
            continue
        if not in_notes_run or _block_is_heading_styled(block):
            blocks[idx] = block.model_copy(update={"space_before_pt": canonical.gap_pt})
            in_notes_run = True


def _block_is_empty_text(block: Block) -> bool:
    """True for text blocks that carry no visible content (parser-side twin
    of ``render.simple_pages._is_empty_text_block``: blank paragraphs render
    nothing, so they neither start a notes section nor split one)."""
    if block.kind != "text":
        return False
    if block.text.strip():
        return False
    return not any(run.text.strip() for run in block.runs)


def _block_is_heading_styled(block: Block) -> bool:
    """True when ``block`` is a heading the trailing-section reroute folded
    into the notes flow ("Bagatelle", "Astuces"): re-inferring the role
    from the block's own text and style says heading again, while plain
    notes prose does not."""
    if block.kind != "text":
        return False
    return infer_role(block.text, block.style_name, block.outline_level) in {
        "heading_1",
        "heading_2",
        "title",
    }


def _clean_title_label(text: str) -> str:
    """Clean the recipe title label of a one-paragraph header.

    Title lines typed with soft breaks join with spaces (the label is a
    single line), and a hidden provenance line ("RECETTE ...") drops out:
    it is the attribution, not part of the title.
    """
    return " ".join(
        line.strip() for line in text.split("\n") if line.strip() and not is_provenance_line(line)
    )


_DEGREE_PLAIN_RE = re.compile(r"(?<=\d)\s*[º⁰](?=\s*[FC])")
_DEGREE_LIKE_EXACT = {"o", "O", "º", "⁰"}


def _normalize_degree_signs(blocks: list[Block]) -> None:
    """Rewrite Word's faked degree signs to the real ``°`` (U+00B0).

    The corpus fakes "350 °F" three ways: a superscript "o" run, the
    ``º``/``⁰`` characters (superscripted or plain). Every degree-shaped
    marker is a temperature (digit before, F/C after), so markers in that
    shape normalize to one glyph — the book renders every temperature
    identically. Non-temperature superscripts (``1er``, footnote markers)
    keep their source look. ``block.text`` is rebuilt from the runs.
    """
    for idx, block in enumerate(blocks):
        if block.kind == "image":
            continue
        changed = False
        if block.runs:
            runs = list(block.runs)
            for i, run in enumerate(runs):
                prev = runs[i - 1].text if i else ""
                nxt = runs[i + 1].text if i + 1 < len(runs) else ""
                shaped = re.search(r"\d\s*$", prev) and re.match(r"\s*[FC]", nxt)
                if run.text in _DEGREE_LIKE_EXACT and shaped:
                    runs[i] = run.model_copy(update={"text": "°", "vert_align": None})
                    changed = True
                    continue
                new_text = _DEGREE_PLAIN_RE.sub("°", run.text)
                if new_text != run.text:
                    runs[i] = run.model_copy(update={"text": new_text})
                    changed = True
            if changed:
                blocks[idx] = block.model_copy(
                    update={"runs": runs, "text": "".join(r.text for r in runs)}
                )
        else:
            new_text = _DEGREE_PLAIN_RE.sub("°", block.text)
            if new_text != block.text:
                blocks[idx] = block.model_copy(update={"text": new_text})


# Whitespace that can trail a block's visible content: typed alignment
# spaces, tab tails, non-breaking and narrow non-breaking spaces. Line
# breaks are excluded — a trailing soft break is a line, not padding.
_TRAILING_WS = " \t\u00a0\u202f\u2007"


def _strip_trailing_whitespace(blocks: list[Block]) -> None:
    """Trim the trailing whitespace off each text block's tail.

    The corpus pads lines with runs of alignment spaces ("¼ tasse de
    beurre" + 33 spaces — the original two-column layout in Word). Word
    never shows them at a line end, but they survive into the IR where
    PowerPoint wraps them into invisible blank lines and layout
    estimators count them as extra wrapped lines — the visible blank
    band before a following section heading. Only the block's tail is
    trimmed: a whitespace run between content runs is interior spacing
    and stays. Pure-whitespace blocks collapse to empty text (renderers
    already skip those). ``block.text`` is rebuilt from the runs.
    """
    for idx, block in enumerate(blocks):
        if block.kind == "image":
            continue
        if block.runs:
            runs = list(block.runs)
            changed = False
            for i in range(len(runs) - 1, -1, -1):
                stripped = runs[i].text.rstrip(_TRAILING_WS)
                if stripped != runs[i].text:
                    runs[i] = runs[i].model_copy(update={"text": stripped})
                    changed = True
                if stripped:
                    break  # last run with visible content: tail trimmed here
            if changed:
                blocks[idx] = block.model_copy(
                    update={"runs": runs, "text": "".join(r.text for r in runs)}
                )
        else:
            stripped = block.text.rstrip(_TRAILING_WS)
            if stripped != block.text:
                blocks[idx] = block.model_copy(update={"text": stripped})


# A Heading-styled section the parser re-routes into the main buckets stops
# scanning ahead at the next recognized section heading (including another
# unrecognized one, so each trailing section decides its own role).
_TRAILING_BOUNDARY_ROLES: set[Role] = {
    "ingredients",
    "steps",
    "notes",
    "heading_1",
    "heading_2",
    "title",
}


def _trailing_section_role(
    paragraphs: list[Paragraph], start: int, numbering_refs: dict[str, str]
) -> Role:
    """Pick the role for a non-synonym heading's trailing section.

    An unrecognized Heading-styled section after the main recipe sections
    ("Bagatelle", "Astuces", "Version Oncle Jacques") falls outside every
    render bucket — the heading and everything typed after it would be
    dropped. Routing it back into a known bucket keeps it: ``ingredients``
    when list items follow (a second ingredient list, rendered two-column
    like the others), else ``notes`` (prose, rendered after the steps
    section as in the source).
    """
    for paragraph in paragraphs[start:]:
        inferred = infer_role(paragraph.text, _style_name(paragraph), _outline_level(paragraph))
        if inferred in _TRAILING_BOUNDARY_ROLES:
            break
        is_list, _is_ordered, _ref = _list_kind(paragraph, numbering_refs)
        if is_list:
            return "ingredients"
    return "notes"


def parse_recipe(stub: RecipeStub, images_dir: Path, config: Config | None = None) -> Recipe:
    """Parse a single .docx into a ``Recipe``.

    Images are extracted into ``images_dir``. Blocks are produced for paragraphs,
    then images (in file-appearance order), then table cells degraded to text.
    When ``config`` selects ``templates.title_spacing``, the title blocks'
    paragraph spacing is normalized to the canonical Title-style values.
    When ``config`` selects ``templates.ingredient_spacing`` / ``steps_spacing``
    ("normalize", the default), list items' paragraph spacing is normalized to
    the canonical uniform values.
    """
    doc = Document(str(stub.source_path))
    resolver = _FormatResolver(doc)
    numbering_refs = _effective_numbering_refs(doc)
    blocks: list[Block] = []
    active_role: Role = "body"
    SECTION_ROLES: set[Role] = {"title", "heading_1", "heading_2", "ingredients", "steps", "notes"}
    # Set once a main recipe section (ingredients/steps/notes) has begun:
    # an unrecognized Heading-styled section after that point is a trailing
    # section the render buckets would otherwise drop.
    seen_main_section = False
    # A hard page-break run ends the page after its paragraph; the next
    # visible block starts the new one. Kept pending across invisible
    # (whitespace) paragraphs so a break-only line still turns the page.
    pending_break = False
    section_turns = _section_turns(doc)
    paragraph_sections = _paragraph_sections(doc)

    for para_idx, paragraph in enumerate(doc.paragraphs):
        text = paragraph.text
        style_name = _style_name(paragraph)
        outline_level = _outline_level(paragraph)
        inferred = infer_role(text, style_name, outline_level)

        # An unrecognized Heading-styled section after the main recipe
        # sections ("Bagatelle", "Astuces", "Version Oncle Jacques")
        # matches no section synonym: route it and its content back into
        # a known bucket so the render keeps it, instead of letting the
        # heading flip ``active_role`` to a heading role that drops
        # everything after it.
        if (
            inferred in {"heading_1", "heading_2"}
            and text.strip()
            and infer_role(text, None, None) == "body"
            and seen_main_section
        ):
            inferred = _trailing_section_role(doc.paragraphs, para_idx + 1, numbering_refs)

        # Update the active section role when we hit a heading/section heading.
        if inferred in SECTION_ROLES:
            active_role = inferred
        if inferred in {"ingredients", "steps", "notes"}:
            seen_main_section = True

        para_props = resolver.effective_paragraph_props(paragraph)
        # Which source section laid this paragraph out, and in how many
        # columns (blocks built later — images, table cells — carry the
        # defaults). Render-side pairing of side-by-side ingredient groups
        # reads these two fields off the IR.
        para_section, para_columns = paragraph_sections[len(blocks)]
        block = Block(
            kind="text",
            role=inferred,
            text=text,
            runs=_runs(paragraph, resolver),
            style_name=style_name,
            outline_level=outline_level,
            alignment=para_props.get("alignment"),
            space_before_pt=para_props.get("space_before_pt"),
            space_after_pt=para_props.get("space_after_pt"),
            line_spacing=para_props.get("line_spacing"),
            line_spacing_exact_pt=para_props.get("line_spacing_exact_pt"),
            source_section=para_section,
            source_columns=para_columns,
        )

        is_list, is_ordered, numbering_ref = _list_kind(paragraph, numbering_refs)
        if is_list:
            block.kind = "list"
            block.is_ordered_list = is_ordered
            block.numbering_ref = numbering_ref
            # List items inherit the current section role (e.g. ingredients/steps).
            if inferred == "body" and active_role in {"ingredients", "steps", "notes"}:
                block.role = active_role
            # Steps are semantically ordered even if the source used a bullet
            # style or plain list formatting.
            if block.role == "steps":
                block.is_ordered_list = True
        elif inferred == "body" and active_role in {"ingredients", "steps", "notes"}:
            # Plain paragraphs under a section heading also inherit the role.
            block.role = active_role

        # Page breaks: the paragraph's own property, or one carried over
        # from an earlier break-only paragraph. A page-turning section
        # boundary (the section that starts after it is typed to begin a
        # fresh page) carries over the same way Word paginates the source.
        if _page_break_before(paragraph) or (pending_break and block.text.strip()):
            block.page_break_before = True
            pending_break = False
        blocks.append(block)
        if _has_page_break_run(paragraph) or section_turns.get(paragraph._element):
            pending_break = True

    # Title resolution. Whitespace-only lines and source attributions
    # ("RECETTE DE CAROLE") never become the title. Preference order:
    # (0) explicitly title-grade typography (a run of >= _TITLE_EXPLICIT_PT,
    #     Word's Title-style default — "Sauce pour " 32pt + "fondue"),
    # (1) first title-styled (or heading_1) non-blank candidate,
    # (2) first non-blank block.
    # A title split across same-size lines is joined for the book label
    # (``recipe.title``) only — blocks stay untouched, so slides and HTML
    # keep flowing from the source 1:1.
    zone_end = next(
        (i for i, block in enumerate(blocks) if block.role in _SECTION_LIMIT),
        len(blocks),
    )

    # A Titre-styled "RECETTE DE ..." line is attribution, not the title.
    for block in blocks[:zone_end]:
        if block.role in {"title", "heading_1"} and is_source_attribution(block.text):
            block.role = "body"

    # Explicit per-run sizes (python-docx); inherited style sizes excluded so
    # uniformly formatted documents never trigger the size-based passes.
    def _explicit_size(idx: int) -> float:
        sizes = [run.font.size.pt for run in doc.paragraphs[idx].runs if run.font.size is not None]
        return max(sizes) if sizes else 0.0

    title = ""
    title_index: int | None = None
    big_pt = max(
        (
            _explicit_size(i)
            for i, block in enumerate(blocks[:zone_end])
            if block.kind == "text" and block.text.strip()
        ),
        default=0.0,
    )
    if big_pt >= _TITLE_EXPLICIT_PT:
        for i, block in enumerate(blocks[:zone_end]):
            if (
                block.kind == "text"
                and block.text.strip()
                and not is_source_attribution(block.text)
                and _explicit_size(i) == big_pt
            ):
                title = block.text.strip()
                title_index = i
                break

    if title_index is None:
        for i, block in enumerate(blocks[:zone_end]):
            if block.kind != "text" or not block.text.strip():
                continue
            if is_source_attribution(block.text):
                continue
            if block.role in {"title", "heading_1"}:
                title = block.text.strip()
                title_index = i
                break
    if title_index is None:
        for i, block in enumerate(blocks):
            if (
                block.kind == "text"
                and block.text.strip()
                and not is_source_attribution(block.text)
            ):
                title = block.text.strip()
                title_index = i
                break
    if title_index is None:
        # Document made only of attribution lines: keep the first non-blank.
        for i, block in enumerate(blocks):
            if block.kind == "text" and block.text.strip():
                title = block.text.strip()
                title_index = i
                break

    piece_indices: list[int] = [title_index] if title_index is not None else []
    if title_index is not None and _explicit_size(title_index) > 0:
        piece_size = _explicit_size(title_index)
        pieces = [title]
        for j in range(title_index + 1, zone_end):
            block = blocks[j]
            if block.kind != "text" or not block.text.strip():
                break
            if block.role in _SECTION_LIMIT or is_source_attribution(block.text):
                break
            # A provenance line already joined ends the title: later
            # same-size paragraphs are the anecdote/note, not pieces.
            if contains_provenance_line(" ".join(pieces)):
                break
            # A provenance line itself is never a title piece (loose
            # "RECETTE ..." catch for title-styled attributions).
            if is_provenance_line(block.text):
                break
            if _explicit_size(j) != piece_size:
                break
            pieces.append(block.text.strip())
            piece_indices.append(j)
        title = " ".join(pieces)

    # A "(2 pages)" marker in the title is layout metadata: it becomes the
    # recipe's page count and is stripped from the displayed title (and its
    # source blocks) so no renderer shows it. A marker-only title
    # ("(2 pages)" with nothing before it) keeps its original display text
    # and the marker is ignored.
    title = _clean_title_label(title)
    stripped_title, page_hint = _strip_page_hint(title)
    if page_hint is not None and stripped_title.strip():
        title = stripped_title
        for idx in piece_indices:
            blocks[idx] = _strip_page_hint_from_block(blocks[idx])
    else:
        # Marker-only title, or no marker in the text at all. Most corpora
        # carry the marker in the source file name instead ("Pain blanc
        # maison (2 pages).docx") — the display title never contains it.
        # Fall back to the stem; nothing needs stripping there.
        page_hint = None
        _, page_hint = _strip_page_hint(stub.source_path.stem.rstrip())

    # Promote the title block to the "title" role so templates can identify it.
    if title_index is not None:
        blocks[title_index].role = "title"

    # Title spacing normalization (optional config): when the policy selects
    # this recipe, the split title pieces merge into one block (one h1 /
    # one slide paragraph — split pieces otherwise render as several stacked
    # headings) and receive the canonical Title-style spacing so all titles
    # sit identically, whatever the source file's own formatting.
    if title_index is not None and _title_spacing_applies(config, stub.recipe_id):
        display_pieces = _title_piece_indices(blocks, title_index, zone_end, piece_indices)
        if len(display_pieces) > 1:
            # The book label joins the pieces too (same convention as the
            # size-split pass above), so the label and the displayed title
            # agree. Computed before merging: the merge rewrites blocks.
            title = _clean_title_label(" ".join(blocks[i].text.strip() for i in display_pieces))
            _merge_title_blocks(blocks, display_pieces)
        _normalize_title_spacing(blocks, [title_index])

    # List-item spacing normalization (optional config): source files mix
    # items that zero their spacing with siblings that inherit the document
    # default (6pt before), so the vertical gaps inside one ingredient or
    # steps list vary item to item. Normalizing here makes the gaps uniform
    # for the PPTX, the HTML preview, and the split/height estimators alike.
    if config is not None:
        _normalize_list_item_spacing(
            blocks,
            {
                "ingredients": resolve_item_spacing(config.templates.ingredient_spacing),
                "steps": resolve_item_spacing(config.templates.steps_spacing),
            },
        )
        # Trailing-notes section spacing (optional config): the gap between
        # the last preparation step and the prose section that follows it
        # ("Astuces", "Bagatelle") is whatever the source carries — usually
        # nearly nothing. Normalizing here fixes it in the IR so both
        # renderers and the height estimators agree.
        _normalize_notes_section_spacing(
            blocks, resolve_notes_spacing(config.templates.notes_spacing)
        )

    # Source page geometry (for split estimation): the body section whose
    # flow area is the largest. Word re-flowed the marked recipes on this
    # page, so it defines the original page-turn position.
    source_page = _source_page_geometry(doc)

    # Extract images and append image blocks at the end.
    images: list[Image] = extract_images(doc, images_dir)
    for image in images:
        blocks.append(
            Block(
                kind="image",
                role="body",
                text="",
                image=image,
            )
        )

    # Degrade tables to text.
    blocks.extend(_blocks_from_tables(doc))

    # Normalize Word's faked degree signs (superscript "o" runs, plain
    # "º"/"⁰") to the real "°" so every temperature renders identically.
    _normalize_degree_signs(blocks)

    # Trim alignment-space padding off block tails so no renderer wraps it
    # into invisible blank lines or counts it as extra wrapped lines.
    _strip_trailing_whitespace(blocks)

    # Config-driven font substitution ([font_remap]): applied here — IR
    # level, after every layout-relevant pass — so the flow estimator, the
    # HTML preview and the PPTX all measure and draw the same face (see
    # ir/font_remap.py).
    blocks = remap_block_fonts(blocks, config.font_remap if config else {})

    return Recipe(
        recipe_id=stub.recipe_id,
        source_path=stub.source_path,
        title=title,
        section_name=stub.section_name,
        is_legacy=stub.is_legacy,
        page_hint=page_hint,
        source_page=source_page,
        blocks=blocks,
        images=images,
    )
