# Pitfalls Research

**Domain:** Local-only Python CLI — recipe `.docx` → `.pptx` + HTML preview
**Researched:** 2026-07-19
**Confidence:** HIGH (domain-specific; cross-checked against STACK.md, ARCHITECTURE.md, FEATURES.md, and locked `01-PLAN.md`)

> Companion to STACK / FEATURES / ARCHITECTURE. Focus: mistakes that turn a one-day script into a two-week refactor for this exact pipeline.

---

## Critical Pitfalls

### Pitfall 1: Heading detection by exact `style.name` string

**What goes wrong:**
Parser only matches `"Heading 1"` / `"Heading 2"` / `"Title"`. French Word installs use `"Titre 1"`, custom styles use other names, and some docs use bold-only visual headings with style `Normal`. Result: entire recipe collapses into one `body` section; role heuristic never fires.

**Why it happens:**
`python-docx` exposes whatever style name is in the OOXML. No locale normalization. Training samples are English US Word defaults.

**How to avoid:**
- Match style names case-insensitively and with a French alias map (`Titre 1` → heading_1, `Titre` → title).
- Fallback: outline level from `paragraph._p.pPr.outlineLvl` when present.
- Fallback: first non-empty paragraph as title if no heading style found.
- Golden fixtures: French-styled headings + Normal-with-bold "title".

**Warning signs:**
`docbuilder validate` shows zero `heading_*` styles on real `data/Recettes/` docs; every section role is `body`.

**Phase to address:** 01-02 (parser + IR)

---

### Pitfall 2: Image extraction via non-existent `Document.images` API

**What goes wrong:**
Code assumes a high-level image list API. `python-docx` has none. Images live at OOXML level (`w:drawing` → `a:blip` → related part blob). Naive code extracts zero images or only the first.

**Why it happens:**
API looks complete for paragraphs/runs; images are a second layer (relationships + binary parts).

**How to avoid:**
- Implement `extract_images` as explicit XML walk (documented in STACK.md).
- Cover: inline images, floating anchors, multiple images per paragraph, images in tables (even if table text is degraded).
- Unit test: fixture with 0, 1, N images; assert bytes + sha256 + EMU dims.

**Warning signs:**
HTML/PPTX have text but blank image placeholders; `.build/book/images/` empty after build.

**Phase to address:** 01-02

---

### Pitfall 3: `python-pptx` silent text overflow (no auto-fit)

**What goes wrong:**
Long recipes overflow the text frame. Content is truncated or clips off-slide. No exception.

**Why it happens:**
Default text frames do not auto-shrink. Templates copy demo layouts sized for short English text; French recipes are longer.

**How to avoid:**
- Every recipe text frame: set `MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE` **or** multi-slide split policy (document choice).
- Snapshot tests with a deliberately long fixture.
- Prefer smaller body font + tighter margins in `simple` before multi-slide complexity.

**Warning signs:**
HTML preview looks fine (scrollable); PPTX opened in Keynote shows cut-off steps.

**Phase to address:** 01-03 (templates + PPTX render)

---

### Pitfall 4: TOC slide links built before final slide order is known

**What goes wrong:**
TOC hyperlinks point at wrong slides after inserts/reorders. `shape.target_slide = slide` binds object identity at assignment time; if slides are inserted later, mental model of "index N = recipe X" drifts.

**Why it happens:**
Builders create TOC first (like HTML), then append recipes. PPTX links are object references, not stable string IDs.

**How to avoid:**
1. Create all slides first (TOC placeholder, dividers, recipes) in final order.
2. Wire TOC hyperlinks last.
3. Assert: `1 + len(sections) + N_recipes == presentation.slides length` and each TOC target title matches.

**Warning signs:**
Clicking TOC entry jumps to wrong recipe; works in one viewer, fails after reorder.

**Phase to address:** 01-03

---

### Pitfall 5: Accented folder names break config lookup and sort order

**What goes wrong:**
`[templates.folders]` keys or `[toc].order` entries don't match walker section names (`Déjeuners et collations`, `Entrées`, `Légumes et condiments`). Templates silently fall back to default; section order is wrong under locale-dependent sort.

**Why it happens:**
NFC vs NFD Unicode on macOS; unquoted TOML keys; `sorted()` without explicit key; clipboard-normalized strings ≠ disk names.

**How to avoid:**
- Always quote TOML keys with accents.
- Normalize paths/names with `unicodedata.normalize("NFC", s)` at the walker boundary.
- Prefer explicit `[toc].order`; never rely on default locale sort for French.
- Integration test loads real folder names from `data/Recettes/`.

**Warning signs:**
Logs show "using default template" for every French section; Bonus appears before Entrées unexpectedly.

**Phase to address:** 01-01 (config + walker), verified in 01-03 (assign)

---

### Pitfall 6: Walker includes junk files (lock files, AppleDouble, non-docx)

**What goes wrong:**
`~$*`.docx lock files, `._*` AppleDouble, `.DS_Store`, stray PDFs cause parse errors or ghost recipes.

**Why it happens:**
Naive `rglob("*.docx")` still picks Word locks matching the pattern on some systems; hidden files need explicit filters.

**How to avoid:**
Skip: names starting with `.` or `~$`; non-`.docx` suffix (casefold); zero-byte files (warn).
Log skipped paths at debug.

**Warning signs:**
Build fails with "not a zip file" / bad OLE while Word has the doc open.

**Phase to address:** 01-01

---

### Pitfall 7: Non-atomic build corrupts last good output

**What goes wrong:**
Build writes directly into `.build/book/`. Mid-failure leaves half HTML, half PPTX, broken image links. User loses last good preview.

**Why it happens:**
"Just write the output dir" is the path of least resistance.

**How to avoid:**
- Write entirely under `.build/book/.tmp/` (or unique staging dir).
- On success: replace previous output via rename swap (POSIX atomic replace of the directory tree root carefully — stage then `os.replace` of final artifacts, or rebuild into tmp and swap directory).
- On failure: delete staging; leave previous `.build/book/` intact.
- Document fail-the-whole-build policy (no partial success).

**Warning signs:**
Failed build still opens a half-updated `index.html`; images 404.

**Phase to address:** 01-01 (paths), 01-03 (finalize write)

---

### Pitfall 8: Image EMU dimensions missing or wrong aspect ratio

**What goes wrong:**
PPTX images stretch/squash. HTML shows correct aspect (browser intrinsic) but PPTX uses wrong width/height.

**Why it happens:**
`InlineShape.width/height` are EMUs when present; some images lack explicit size; confusing px with EMU (914400 EMU/inch).

**How to avoid:**
- Store `width_emu` / `height_emu` from docx when available.
- If missing: read pixel size from image bytes (minimal header parse or optional Pillow later) and compute EMUs at 96 dpi assumption — document the assumption.
- Template fit: preserve aspect; letterbox into placeholder, never force both dimensions independently unless aspect matches.

**Warning signs:**
Hero images look circular/stretched only in PPTX.

**Phase to address:** 01-02 (capture), 01-03 (embed)

---

### Pitfall 9: Template claims fields the IR doesn't provide

**What goes wrong:**
Template `template.json` lists fields; renderer does `recipe.ingredients` but IR only has generic `sections` with roles. AttributeError mid-build after 40 recipes.

**Why it happens:**
Wishful schema — templates designed against "nice recipe model" instead of actual PARSE-02 section-agnostic IR.

**How to avoid:**
- Single IR contract in `ir/models.py`; templates only consume that.
- `template.json` fields map to accessors that query sections by role with empty fallback.
- Build warns (does not crash) when preferred role missing; still renders body.
- Assignment resolver logs template choice; validate command prints roles present.

**Warning signs:**
Works on one golden "perfect" recipe; fails on real Desserts folder.

**Phase to address:** 01-02 (IR), 01-03 (templates)

---

### Pitfall 10: Section role heuristic too strict / too loose

**What goes wrong:**
Strict: `Ingrédients` with accent fails `^ingredients?$` if accents stripped wrong; steps labeled `Préparation` never match → everything is body.
Loose: matching "note" inside longer headings mis-tags sections.

**Why it happens:**
Plan specifies simple regex; real French recipes use `Ingrédients`, `Préparation`, `Instructions`, `Méthode`, `Notes`.

**How to avoid:**
- Accent-fold for match (`unicodedata` + strip combining marks) then lower-case.
- Allow small synonym list: ingredients, ingredient, ingredients; steps, step, method, preparation, preparations, instructions; notes, note, remarques.
- Keep non-matches as `body` (PARSE-02).
- Fixture: `Ingrédients` → ingredients; `Step-by-step` → body (per plan) unless you consciously expand synonyms — document the choice.

**Warning signs:**
Two-column template always empty on ingredients column for French docs.

**Phase to address:** 01-02

---

### Pitfall 11: Idempotent build is not byte-identical

**What goes wrong:**
"Build twice = identical output" fails because `python-pptx` rewrites core props (modified time, revision), zip entry order differs, or image write order is dict-iteration order.

**Why it happens:**
OOXML packages aren't designed for hermetic builds.

**How to avoid:**
- Don't promise byte-identical PPTX in v1 success criteria; promise structural identity (slide count, text, image hashes).
- If byte-identical required: normalize zip order + strip volatile core properties after save.
- HTML can be closer to identical if templates are deterministic.

**Warning signs:**
CI flake on `diff book.pptx book.pptx.bak`.

**Phase to address:** 01-03 verification (adjust criterion)

---

### Pitfall 12: `Recette Ancien Format/` silently poisons or silently drops

**What goes wrong:**
Include without warning → ugly inconsistent slides. Exclude without logging → user thinks tool is broken.

**Why it happens:**
Legacy folder name is special-cased only in comments, not in walker policy.

**How to avoid:**
- Default: include, force template `simple`, log WARNING once per folder.
- Config flag later: `exclude_folders = [...]`.
- README documents the policy.

**Warning signs:**
User opens PPTX, half the book looks "wrong format", no CLI warning.

**Phase to address:** 01-01 (policy + log), 01-03 (template force)

---

### Pitfall 13: Google Slides import breaks internal hyperlinks / fonts

**What goes wrong:**
TOC links work in PowerPoint, dead after "Open with Google Slides". Fonts substitute; layout shifts.

**Why it happens:**
Import is a lossy conversion. Not under our control. Users still expect magic.

**How to avoid:**
- README: PPTX is source of truth; Slides import is best-effort; re-check TOC after import.
- Prefer standard fonts (Calibri/Arial) in templates.
- Smoke-test once manually; don't block v1 on Slides parity.
- Success criteria: openable in PowerPoint/Keynote/LibreOffice first.

**Warning signs:**
Support requests only about Slides, not local PPTX.

**Phase to address:** 01-01 (README), 01-03 (font choices)

---

### Pitfall 14: Tables degraded to garbage text without tests

**What goes wrong:**
Ingredient tables become run-together text or dropped rows. User thinks parser is broken.

**Why it happens:**
v1 IR has no table model; naive `paragraph.text` misses table cells.

**How to avoid:**
- Explicit table walk: each cell → text block with `style_hint` normal, or single list of lines.
- Fixture with a table; assert non-empty text extraction.
- Log debug: "table degraded to text" once per recipe.

**Warning signs:**
Recipes that are "mostly table" produce near-empty slides.

**Phase to address:** 01-02

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Single mega-template for all recipes | Ships faster | Unreadable PPTX for image-heavy recipes | Never for v1 default path — ship ≥2 layouts |
| Skip atomic staging | Less path code | Corrupt `.build/` on failure | Never |
| Hardcode section order in Python | No TOML | User can't reorder without code change | Never — use `docbuilder.toml` |
| Catch-all `except Exception` in parse loop | "Build continues" | Silent data loss | Never — fail whole build with recipe path |
| Copy-paste 5 nearly identical templates | Fast first draft | 5× bugfix cost | OK for day 1 if extract shared helpers within same plan |
| Promise byte-identical PPTX | Nice test | Flaky CI | Prefer structural asserts |

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| `python-docx` styles | Assume English style names | Alias map + outlineLvl fallback |
| `python-docx` images | Expect `doc.images` | OOXML relationship walk |
| `python-pptx` TOC links | Build TOC before slides exist | Create slides, then link |
| `python-pptx` text | Assume wrap/fit | Auto-size or multi-slide policy |
| `tomllib` + French keys | Unquoted keys / NFD paths | Quoted keys + NFC normalize |
| Google Slides import | Treat as primary target | Manual handoff; document lossiness |
| Word lock files | Glob all `*.docx` | Skip `~$` and hidden |

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Re-load every template module per recipe | Slow builds, import side effects | Load templates once per build | ~100+ recipes |
| Keep full image bytes in IR | RAM spike | Bytes on disk under `.build/.../images/`; IR holds path + hash | Many multi-MB photos |
| Re-parse all docx on tiny template edit | Slow iteration | Accept full rebuild in v1; watch mode is v1.x | Painful at 200+ recipes |
| Open PPTX in memory twice (write + verify) | Double peak RAM | Verify via re-open in tests only | Low risk for personal library |

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Template `render_html` executes untrusted Python from `templates/` | Arbitrary code as user | v1: templates are trusted repo code only; don't load templates from recipe folder |
| Jinja2 autoescape off for recipe text | XSS if HTML preview opened and content had scripts | Escape all recipe-derived text in HTML; only chrome is trusted Jinja |
| Writing images with path from docx name | Path traversal into unexpected dirs | Image paths = `images/<sha256>.<ext>` only; never use original filename as path |
| `validate` pretty-prints full paths including secrets | Unlikely here (no secrets) | Still avoid dumping env |

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Stack traces on bad docx | User can't fix | Rich error: path + reason + "run validate" |
| Empty build success with 0 recipes | Confused | Exit non-zero or loud warning if zero docx found |
| HTML-only success messaging | User misses PPTX path | Print both output paths prominently |
| No log of template assignment | Can't debug layout | Info log: `recipe_id → template` |
| Legacy folder silent | Missing/ugly recipes | WARNING + simple template |

## "Looks Done But Isn't" Checklist

- [ ] **Heading parse:** Real Recettes sample shows non-body roles where expected — not only English fixtures
- [ ] **Images:** At least one recipe with hero image appears in both HTML and PPTX
- [ ] **TOC links:** Click TOC → correct recipe in PowerPoint (not only HTML anchors)
- [ ] **Accent paths:** `Déjeuners et collations` loads and orders correctly from config
- [ ] **Atomic failure:** Kill build mid-way; previous `.build/book` still valid
- [ ] **Junk skip:** Open a docx in Word (lock file present); build still succeeds
- [ ] **Overflow:** Long recipe fixture doesn't clip in PPTX
- [ ] **Zero google deps:** `grep -r "googleapiclient\|google.auth" src/` empty
- [ ] **validate:** `docbuilder validate path.docx` prints IR tree exit 0
- [ ] **clean:** `docbuilder clean` removes `.build/` 

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Wrong heading detection | MEDIUM | Expand alias map; re-run validate on fixtures; no IR migration if roles recomputed each build |
| Missing images | MEDIUM | Fix extractor; rebuild; hashes change paths safely |
| TOC wrong links | LOW | Fix order of operations; rebuild |
| Corrupt `.build/` | LOW | `docbuilder clean && docbuilder build` if atomic was skipped; if atomic works, just rebuild |
| Template field mismatch | MEDIUM | Align templates to IR; add warning path |
| Unicode folder mismatch | LOW | NFC normalize + fix TOML keys |

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| Heading style locale | 01-02 | French fixture + real folder sample |
| Image XML extraction | 01-02 | Multi-image fixture; images dir non-empty |
| PPTX text overflow | 01-03 | Long-text snapshot / manual open |
| TOC link order | 01-03 | Click-test + slide count assert |
| Accent config/sort | 01-01 | Load real section names; order test |
| Junk files | 01-01 | Lock-file fixture skipped |
| Non-atomic build | 01-01/01-03 | Failure injection leaves old build |
| EMU aspect ratio | 01-02/01-03 | Image shape assert |
| Template/IR mismatch | 01-03 | Missing-role recipe still builds |
| Role heuristic accents | 01-02 | `Ingrédients` → ingredients |
| Byte-identical myth | 01-03 | Structural identity tests only |
| Legacy folder policy | 01-01 | Warning in log |
| Slides import loss | 01-01 docs | README handoff section |
| Tables → text | 01-02 | Table fixture non-empty |

## Sources

- Locked plan: `oldplan/.planning/phases/01-foundation/01-PLAN.md`
- Stack research: `.planning/research/STACK.md` (python-docx 1.2.0 / python-pptx 1.0.2 notes, no `Document.images`, auto-fit gap)
- Architecture research: `.planning/research/ARCHITECTURE.md` (atomic staging, BookTree, TOC link-last)
- Features research: `.planning/research/FEATURES.md` (anti-features / out of scope)
- Project context: `.planning/PROJECT.md`
- Upstream library behavior: python-docx / python-pptx OOXML models (scanny); tomllib Unicode key handling; macOS NFD filenames

---
*Pitfalls research for: local docx→pptx+HTML recipe book CLI*
*Researched: 2026-07-19*
*Written by orchestrator (researcher subagent cancelled twice; filesystem write via Python to avoid stalled Write tool on this path)*
