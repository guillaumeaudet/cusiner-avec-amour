# Phase 1: Foundation MVP - Context

**Gathered:** 2026-07-19
**Status:** Ready for planning
**Mode:** --auto (decisions from idea plan open questions + research recommended defaults)

<domain>
## Phase Boundary

User can run `docbuilder build` on a local folder of recipe `.docx` files and get a book-shaped `.pptx` plus HTML preview — with TOC from folder hierarchy, section dividers, and consistent template-driven layout — with zero network and zero auth.

Internal plans (not separate roadmap phases):
- 01-01 Scaffold + config + folder walker
- 01-02 Parse + IR + images + validate
- 01-03 Templates + dual render + TOC + atomic write + clean

</domain>

<decisions>
## Implementation Decisions

### Book page size
- **D-01:** Default PPTX page size is **6" × 9" portrait** (US trade paperback trim). Configurable in `docbuilder.toml` under `[output]` (e.g. `page_width_in`, `page_height_in`).
- **Rationale (auto):** Better first print handoff than 16:9 slides; A5 landscape is awkward for long French recipe text. User can change config without code.

### Default template
- **D-02:** Global default template is **`image-top`** (not `simple`).
- **Rationale (auto):** Most recipes in the corpus have hero images; better first impression. `simple` remains available and is forced for legacy folder (D-04).

### Per-folder template defaults (starter config)
- **D-03:** Ship example `[templates.folders]` in `docbuilder.toml` (user-editable):
  - `Plats principaux` → `image-top`
  - `Desserts` → `two-column`
  - `Entrées` → `image-left`
  - Other folders → fall through to global default (`image-top`)
- Assignment order locked: per-recipe override → per-folder → global default.

### `Recette Ancien Format/` policy
- **D-04:** **Include** the folder in the build; log a **WARNING** once; force template **`simple`** unless a per-recipe override exists.
- **Rationale (auto):** Matches idea plan recommendation; avoids silent drop and reduces layout breakage from inconsistent legacy docs.

### Recipe ID stability
- **D-05:** `recipe_id` = `.docx` filename without extension (NFC-normalized). Not content hash.
- Already locked in PROJECT.md; reconfirmed.

### Section / TOC order
- **D-06:** Prefer explicit `[toc].order` in `docbuilder.toml`. Fallback: NFC-normalized alphabetical by section name (not locale-dependent strcoll).
- Default order seed (from idea plan): Plats principaux, Entrées, Desserts, Salades, Soupes, Légumes et condiments, Déjeuners et collations, Bonus — then any remaining folders (including Recette Ancien Format last if present).

### Unicode / path normalization
- **D-07:** Normalize all section names and recipe_ids with `unicodedata.normalize("NFC", s)` at the walker boundary. Quote accented keys in TOML examples.

### Heading / section-role detection
- **D-08:** Match heading styles case-insensitively; include French aliases (`Titre 1` → heading_1, `Titre` → title). Fallback to outlineLvl when present.
- **D-09:** Role heuristic: accent-fold + lower-case; synonyms allowed for ingredients / steps|method|preparation|instructions / notes|remarques. Non-matches stay `body` (PARSE-02).
- **D-10:** First non-empty paragraph may supply `title` if no title/heading_1 found.

### Images
- **D-11:** Extract via OOXML walk (no `Document.images` API). Dedup by sha256; store under build images dir as `<sha256>.<ext>`.
- **D-12:** Preserve EMU width/height when present; if missing, fit placeholder while preserving aspect ratio (do not stretch independently).
- **D-13:** No Pillow in v1 — pass-through bytes.

### Tables
- **D-14:** Degrade tables to text lines (cell text joined); log debug once per recipe. No table IR in v1.

### Long recipe / PPTX overflow
- **D-15:** Prefer **`MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE`** (or equivalent) on body text frames in v1. **No multi-slide split** in v1.
- **Rationale (auto):** Keeps one-slide-per-recipe contract (OUT-02); multi-slide is higher complexity.

### TOC construction order
- **D-16:** Create all slides first (TOC placeholder, section dividers, recipes) in final order; **wire TOC hyperlinks last** via `shape.target_slide`.
- HTML TOC uses normal hyperlinks to section/recipe anchors/pages.

### Templates layout
- **D-17:** Ship five templates: `simple`, `image-top`, `image-left`, `two-column`, `cover` (dividers).
- **D-18:** Per-recipe renderers are imperative Python (`render_html.py` / `render_pptx.py`); Jinja2 only for layout chrome (header/footer/TOC wrapper) under `templates/_layout/`.
- **D-19:** `template.json` declares name, description, fields used; missing preferred roles warn, do not crash — still render body.

### Build / CLI behavior
- **D-20:** Atomic publish: build into staging under output path, then replace prior successful output only on full success. Fail-the-whole-build on any recipe parse/render error (clear path + reason).
- **D-21:** CLI: `build`, `validate <docx>`, `clean` (optional `--keep-images` if cheap; otherwise plain remove `.build/`).
- **D-22:** Zero network; no google-* deps; no `.env` / OAuth.
- **D-23:** Types named early: `BookTree` (walker result), `BuildContext` / `BuildPaths` (config + staging paths + logger).

### Walker filters
- **D-24:** Skip hidden names (`.` prefix), Word locks (`~$`), non-`.docx` (casefold). Empty folders: no error, debug log.

### Output paths
- **D-25:** Default output `.build/book/` with `index.html`, `book.pptx`, `images/`, and per-recipe HTML pages as needed by the HTML renderer design in the idea plan.

### Agent discretion (planner/researcher may decide)
- Exact package layout under `src/docbuilder/` (must match idea plan packages: `ingest/`, `ir/`, `render/`, `templates/`)
- Exact Rich progress / build report formatting
- Fixture generator script details for golden docx
- Whether HTML is multipage (`pages/...`) vs single `index.html` with sections — prefer idea plan multipage + index if both are cheap; otherwise single-file index with in-page anchors is acceptable if multipage slips
- Snapshot test tooling details

</decisions>

<auto_log>
## Auto-selection log

```
[--auto] Selected all gray areas: page size, default template, folder template map, legacy folder, recipe id, toc order, unicode, headings/roles, images, tables, overflow, toc link order, template layout, build/cli, walker, output paths.

[auto] Page size — Q: "Default book page size?" → Selected: "6x9 portrait" (recommended for print handoff)
[auto] Default template — Q: "Global default?" → Selected: "image-top" (recommended; hero images common)
[auto] Legacy folder — Q: "Recette Ancien Format handling?" → Selected: "include + warning + simple" (idea plan recommendation)
[auto] Recipe ID — Q: "Stable id source?" → Selected: "filename stem" (PROJECT.md locked)
[auto] Overflow — Q: "Long recipe PPTX policy?" → Selected: "text auto-fit, single slide" (keeps OUT-02)
[auto] TOC links — Q: "When to wire hyperlinks?" → Selected: "after all slides created" (ARCHITECTURE.md)
```
</auto_log>

<specifics>
## Specific Ideas

- Idea document: `oldplan/.planning/phases/01-foundation/01-PLAN.md` is the primary task breakdown for 01-01 / 01-02 / 01-03.
- Iteration loop: edit `templates/` → `docbuilder build` → open HTML preview.
- Final handoff: user opens `.pptx` locally or imports to Google Slides manually (best-effort; not parity-tested as a gate).

</specifics>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope & tasks
- `oldplan/.planning/phases/01-foundation/01-PLAN.md` — full 01-01/01-02/01-03 tasks, verification, out of scope, open questions (now answered above)
- `.planning/ROADMAP.md` — Phase 1 goal, success criteria, plan list
- `.planning/REQUIREMENTS.md` — OPS/INGEST/PARSE/OUT/TOC/VAL IDs

### Research
- `.planning/research/SUMMARY.md` — stack, architecture, pitfalls, roadmap implications
- `.planning/research/STACK.md` — pinned deps, no Document.images, pptx auto-fit gap
- `.planning/research/ARCHITECTURE.md` — BookTree, BuildContext, atomic build, TOC link-last
- `.planning/research/FEATURES.md` — table stakes / anti-features
- `.planning/research/PITFALLS.md` — French styles, junk files, overflow, unicode

### Project
- `.planning/PROJECT.md` — core value, constraints, key decisions

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `data/Recettes/` — real corpus with 9 French section folders (gitignored content may still exist locally)
- `oldplan/` — historical Google-Slides plan; do not implement OAuth/Drive paths from it

### Established Patterns
- Greenfield: no `src/docbuilder/` yet — create from idea plan layout
- Package manager: `uv`; Python >=3.11

### Integration Points
- None yet (first phase)

</code_context>

<deferred>
## Deferred Ideas

- Watch mode, PDF export, Drive pull, Pillow optimize, table IR, multi-source roots, EPUB — v1.x / v2 per REQUIREMENTS.md
- Multi-slide split for overflowing recipes — revisit if auto-fit proves inadequate on real corpus
- Byte-identical PPTX — out of scope; structural identity only

</deferred>

---
*Phase: 01-foundation-mvp*
*Context gathered: 2026-07-19 (--auto)*
