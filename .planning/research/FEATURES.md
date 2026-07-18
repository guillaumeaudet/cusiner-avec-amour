# Feature Research

**Domain:** Google-Docs → Google-Slides conversion tool, with a recipe-book (print-ready) target use case.
**Researched:** 2026-07-18
**Confidence:** HIGH on Stack/Architecture facts (Google Workspace API docs are authoritative and current); MEDIUM on competitor feature mapping (Blurb/Atticus are sampled, not deeply analyzed); LOW on the "open-source doc-to-deck tool" landscape (local web search returned empty — that segment is sparse anyway, see Gaps).

---

## Feature Landscape

Features are organized by capability area (per the orchestrator's grouping brief), with each row tagged Table Stake (TS) / Differentiator (DIFF) / Anti-Feature (ANTI). Complexity is **L**ow / **M**ed / **H**igh. "Doc" = source Google Doc, "Slide" = output Google Slides page.

### 1. Ingestion — getting Docs from Drive

| Feature | Category | Complexity | Why |
|---|---|---|---|
| Google OAuth / service-account auth (read Docs, write Slides) | TS | L | Non-negotiable. Docs/Slides APIs both require it; user already has Google account. Source: [Docs API auth](https://developers.google.com/workspace/docs/api/auth), [Slides API auth](https://developers.google.com/workspace/slides/api/scopes). |
| List/select recipe Docs from a source Drive folder | TS | M | The whole point — batch input. Drive `files.list` with `q: mimeType = 'application/vnd.google-apps.document' AND '<folderId>' in parents` is the standard pattern. Source: [Docs API — Document](https://developers.google.com/workspace/docs/api/concepts/document). |
| Resolve Drive folder by name/ID from CLI flag | TS | L | UX minimum — user shouldn't paste 44-char folder IDs. |
| Persist a manifest of last-run (doc-id ↔ slide-id) for incremental re-runs | DIFF | M | Lets `docbuilder update` skip unchanged Docs and re-target only edited ones. Big quality-of-life win for a "re-do when one recipe changes" workflow. |
| Watch folder for changes (auto-trigger) | ANTI | M | Scope creep. CLI invocation on demand is enough for a personal tool. |

### 2. Parsing — Docs → Intermediate Representation (IR)

| Feature | Category | Complexity | Why |
|---|---|---|---|
| Pull full Doc content via `documents.get` | TS | M | Core input step. Returns the full `Body` → `StructuralElement` → `Paragraph` / `ParagraphElement` tree. Source: [Docs API — Structure](https://developers.google.com/workspace/docs/api/concepts/structure). |
| Preserve headings (Title, H1–H6) | TS | M | "Heading" is the only reliable way to identify the recipe title and any section labels without NLP. Source: [Docs API paragraph styles](https://developers.google.com/workspace/docs/api/concepts/structure). |
| Preserve lists (bulleted + numbered) | TS | M | Recipe ingredients and steps are almost always lists. Losing list-ness is the single most visible quality regression. |
| Preserve inline text formatting (bold, italic, underline) | TS | L | Cheap; preserved via `TextStyle` in the Doc JSON. |
| Preserve paragraph-level alignment + line spacing hints | TS | L | Cheap; preserved via `ParagraphStyle`. |
| Preserve Doc ID + Doc name as metadata on each IR node | TS | L | Foundation for traceability — TOC, "back to source" links, and global edit targeting all depend on this. |
| Persist IR to disk (JSON) between runs | DIFF | M | Decouples ingest from layout, enables fast re-runs and global edits without re-parsing. This is the "parse to IR, not direct Doc→Slide streaming" decision in PROJECT.md, made explicit. |
| Auto-detect "Ingredients" vs "Steps" / recipe-NLP | ANTI | H | Explicitly Out of Scope in PROJECT.md. Recipe authors in this tool will follow a convention; we don't read it for them. |
| Preserve tables, comments, suggestions, footnotes, tab structure | ANTI | M | Tables-as-content (vs tables-as-grid-layout) and collaboration artifacts are not part of the recipe-book use case; parsing them adds complexity for zero value. |
| Convert `AutoText` (page numbers) | ANTI | L | Book uses real page numbers from printed page, not from Doc. |

### 3. Image Handling

| Feature | Category | Complexity | Why |
|---|---|---|---|
| Re-embed Doc images onto the corresponding slide | TS | M | A recipe book without pictures is broken. Slides `createImage` requires a **publicly accessible URL**; the work is making the image reachable. Source: [Add images to a slide](https://developers.google.com/workspace/slides/api/guides/add-image). |
| Preserve image order relative to surrounding text | TS | M | Read inline-image `startIndex` and insert in document order on the slide. Source: [Docs API structure — InlineImage](https://developers.google.com/workspace/docs/api/concepts/structure). |
| Stay within Slides image limits (≤50 MB, ≤25 MP, PNG/JPEG/GIF) | TS | L | API hard limit. Mostly relevant for very large food photos; most recipes are fine. Source: [Slides API image guide](https://developers.google.com/workspace/slides/api/guides/add-image). |
| Use existing image in Drive as a single source of truth (don't duplicate) | DIFF | M | Avoids wasting Drive quota; user re-edits the source image once. Trade-off: image must be readable by the Slides service. |
| Local image cache (download once, re-upload only on change) | DIFF | M | Performance on re-runs; also sidesteps the "public URL" issue if combined with a tiny local HTTP server during the batch update. |
| Auto-crop, color-correct, retouch images | ANTI | H | Cookbook tools (Blurb BookWright) do this; requires a third-party image pipeline. Out of scope — user picks/processed images in their Doc. |
| Re-anchor floating/wrapped images (text wrap) | ANTI | H | Doc's "wrap text" doesn't map cleanly to Slides' free-form positioning. Acceptable to fall back to "inline image, top-to-bottom flow on slide." |

### 4. Layout / Templating

| Feature | Category | Complexity | Why |
|---|---|---|---|
| Apply a master template (font, color palette, cover, default text styles) | TS | M | "Consistent layout across slides" is in PROJECT.md (`OUT-03`, `OUT-04`). Without this, each slide looks hand-rolled. |
| Book-sized slide dimensions (custom page size, e.g., 6×9 in trade book or 8.5×11 magazine) | TS | L | PROJECT.md says "output is intended to be exported as a book" (`PRINT-01`). Slides `updatePageProperties` (in `batchUpdate`) sets this. Source: [Create and manage presentations](https://developers.google.com/workspace/slides/api/guides/presentations). |
| Cover slide + section dividers + blank/closing slides | TS | M | A "book" needs a cover and (optionally) dividers. The Slides API exposes `CreateSlideRequest` with `LayoutReference` for predefined layouts. |
| One slide (or one slide group) per recipe | TS | M | The core unit. The IR must already have stable recipe IDs for this to be re-runnable. |
| Configurable template (user-editable YAML/JSON) | DIFF | M | Replaces "hardcoded theme" with "what the user wants for this book." Project's user is technical; YAML fits. |
| Reorder recipes (drag-to-reorder CLI) | DIFF | M | Cookbooks are usually ordered by category (Starters → Mains → Desserts). Without reorder, recipes are in Drive-file-id order. |
| Section dividers (per category) | DIFF | M | Cookbook convention. Needs category metadata on each recipe (free-form tag in Doc title, or front-matter config). |
| Source-Doc name + page reference on each slide (footer) | DIFF | L | Print-time provenance: "Recipe 12 — Page 47 — from `brownies.docx`". Built on top of the preserved Doc ID metadata. |
| Per-recipe author/byline | DIFF | L | Common in multi-author cookbooks. Free-form Doc metadata → footer text. |
| Per-recipe image-grid layout (hero + thumbnails) | ANTI | H | Layout polish — explicitly out of scope per PROJECT.md ("final layout polish happens manually in Slides"). |
| Drop-cap, custom typography, mixed fonts | ANTI | M | Print-design concerns. Tool delivers structure; Slides user finalizes. |
| Recipe-card sized frames (2-column spread) | ANTI | H | The user wants a single-column printed book per PROJECT.md. Multi-column layout is a different artifact (InDesign/Inscape territory). |

### 5. Global Edits

| Feature | Category | Complexity | Why |
|---|---|---|---|
| Run a global edit on the existing deck (footer, font swap, color change) | TS | M | "EDIT-01" in PROJECT.md — without this, every change re-ingests everything. Slides API supports this directly via `replaceAllText`, `UpdateTextStyleRequest`, `UpdateShapePropertiesRequest` in `batchUpdate`. Source: [Merge data into Slides](https://developers.google.com/workspace/slides/api/guides/merge). |
| Edit operations target the existing deck (don't rebuild from scratch) | TS | M | The whole point — preserves the user's manual layout work between runs. |
| Edit operations are idempotent (safe to re-run) | TS | L | E.g., a footer-append that detects "footer already present" and replaces. |
| A small set of pre-defined global edit commands (`add-footer`, `swap-font`, `add-tag`, `recolor`) | DIFF | M | Higher-level than raw Slides API. Maps to PROJECT.md's example: "add a footer with book title to every slide." |
| Custom user-supplied edit operations | DIFF | H | Could be expressed as a template/JSON of `batchUpdate` request objects. Defer to v1.x once the standard set is proven. |
| Undo a global edit | ANTI | M | Drive revision history already covers this for free (per PROJECT.md). |

### 6. Table of Contents

| Feature | Category | Complexity | Why |
|---|---|---|---|
| Auto-generated TOC slide listing every recipe with its page number | TS | M | "OUT-02" in PROJECT.md — explicit requirement. |
| TOC page numbers reflect the **actual** slide order in the deck | TS | M | Numbers must be stable across re-runs → depends on stable recipe IDs + deterministic slide ordering. |
| TOC entries are hyperlinks to their target slide | DIFF | L | Click-to-jump in Slides; trivial via `batchUpdate` link request. |
| TOC uses the same master template (font, color) | DIFF | L | Just renders TOC with the same text styles as the rest. |
| Multi-level TOC (categories → recipes) | DIFF | M | Cookbook convention. Depends on section-divider feature being present. |
| Index (alphabetical, by ingredient) | ANTI | H | Cookbook tools offer this; out of scope. Re-doing on every re-run is expensive. |

### 7. Export

| Feature | Category | Complexity | Why |
|---|---|---|---|
| Generated deck lives in user's Drive (configurable folder) | TS | L | Default behavior: Slides API creates in root, then Drive `files.update` moves it. Source: [Create and manage presentations](https://developers.google.com/workspace/slides/api/guides/presentations). |
| Documented one-click "File → Download → PDF" path for the user | TS | L | PRINT-02 in PROJECT.md. Slides UI handles this; tool just needs to print the URL at the end. |
| Tool emits a direct URL to the generated deck | TS | L | `https://docs.google.com/presentation/d/<id>/edit`. |
| Optional: `docbuilder pdf` downloads PDF via Slides export | DIFF | M | Drive `files.export` with `application/pdf` mime. Useful for CI, but not the primary path. |
| Direct print-ordering integration (Blurb API, Ingram, etc.) | ANTI | H | Out of scope. User exports PDF and uploads to their printer of choice. |
| ePub / Kindle export | ANTI | M | Different artifact (reflowable), not in PROJECT.md. |
| ODF/PowerPoint export | ANTI | M | User can do this from Slides UI if they need it. |

### 8. CLI / UX

| Feature | Category | Complexity | Why |
|---|---|---|---|
| Local CLI / single binary / single Python entry point | TS | M | "OPS-01" in PROJECT.md. User is technical. |
| `docbuilder build --folder <id> --template <path>` one-shot flow | TS | M | Success metric is "one-command end-to-end." |
| `docbuilder update` — incremental rebuild (re-parses only changed Docs) | DIFF | M | Cookbook authoring is iterative. This is the "re-do all of the above when one recipe changes" friction-killer from PROJECT.md. |
| `docbuilder edit <command>` — pre-defined global edits (footer, font, tag) | DIFF | M | Couples to the global-edits feature above. |
| Credentials via env var or local config, never committed | TS | L | "OPS-02" in PROJECT.md. Standard pattern: `~/.config/docbuilder/credentials.json` + `.gitignore`. |
| Structured progress output (which recipe is being processed) | TS | L | For a 50-recipe book, the user wants to see progress. |
| Dry-run mode (`--dry-run` lists planned actions) | DIFF | L | Cheap to add; high signal for debugging. |
| A small web UI / WYSIWYG preview | ANTI | H | Personal CLI tool. The final visual layout happens in Slides UI itself. |
| Real-time collaboration / multi-user | ANTI | H | PROJECT.md: "single-user local CLI." |
| Notifications (email, Slack) when build finishes | ANTI | M | Personal tool — terminal output is enough. |
| Automatic retry on transient API errors | DIFF | L | Google APIs occasionally 429/5xx. Exponential-backoff wrapper is ~30 lines. |
| Caching of `documents.get` responses on disk | DIFF | M | Speeds up `update`. Couples to IR persistence above. |
| Versioning / rollback of generated decks | ANTI | L | PROJECT.md: "user manages via Google Drive revision history." |

---

## Feature Dependencies

```
[Google Auth]
    └──requires──> [List Docs from folder]
                       └──requires──> [Fetch Doc content (documents.get)]
                                          │
                                          ├──> [Parse to IR]
                                          │       │
                                          │       └──> [Persist IR to disk] ──enhances──> [docbuilder update]
                                          │
                                          ├──> [Re-embed images]  ──conflicts──> [Auto-crop images]   (chose A)
                                          │
                                          └──> [Preserve Doc ID + name]
                                                  │
                                                  └──> [TOC + page numbers]   (B requires A; A requires stable ordering)
                                                  └──> [Global edit targeting by recipe ID]

[Master template] ──applied at──> [Create Slides deck] ──adds──> [One slide per recipe]
                                                                          │
                                                                          └──> [Reorder recipes]  (D requires C; C requires A)

[Existing deck] ──target of──> [Global edit commands]   (E requires the deck already exists → F must come first)
[Existing deck] ──target of──> [TOC link generation]    (same)
```

### Dependency notes

- **TOC requires stable recipe-ID + slide-order scheme.** Without stable IDs, every re-run re-numbers the TOC. Implementation: assign each recipe a slug (Doc-name slug or a user-supplied id) at parse time; record the doc-id ↔ slide-id ↔ recipe-id ↔ slide-position manifest. TOC generation is a deterministic function of that manifest.
- **Global edits require the deck to exist.** Therefore any `edit` command assumes a prior `build` or `update`; the CLI should error out helpfully if no manifest is found.
- **Re-embed images conflicts with auto-crop:** auto-cropping is a write transformation; re-embedding is a copy-by-reference operation. Picking one matters — and the project (per its Out-of-Scope) picks re-embed-only. Document this in the planner so they don't accidentally couple these features.
- **Reorder requires stable recipe IDs.** The reorder step changes *slide order* but not *recipe identity*; TOC must be re-generated after reorder.

---

## MVP Definition

### Launch with (v1) — minimum to validate the concept

- [ ] **Google OAuth / service-account auth** — without it, nothing else runs.
- [ ] **List recipe Docs from a folder by ID** — primary input.
- [ ] **Parse a single Doc → in-memory IR** (title, body sections, lists, inline images, basic text formatting, Doc ID/name).
- [ ] **Create a new Slides deck** with book-sized page dimensions.
- [ ] **Add one slide per recipe** to the deck, populated from the IR.
- [ ] **Re-embed images on the slide** (using their existing Drive URL or uploaded copy).
- [ ] **Apply a master template** (single hardcoded theme is fine for v1; YAML comes later).
- [ ] **Add a cover slide + TOC slide** at the front of the deck, with TOC entry = recipe title and "page" = current slide position.
- [ ] **Move the generated deck to a user-specified Drive folder**.
- [ ] **Print a success message with the deck URL** at the end.
- [ ] **Credentials in env var / local config, never committed.**
- [ ] **One CLI command runs the whole pipeline.**

### Add after validation (v1.x)

- [ ] **Persist IR to disk** — enables `update` mode and faster iteration.
- [ ] **`docbuilder update`** — incremental rebuild using the IR cache.
- [ ] **YAML-configurable master template** (font, color, cover image).
- [ ] **`docbuilder edit add-footer --text "..."`** — pre-defined global edit.
- [ ] **`docbuilder edit swap-font --from Roboto --to Playfair`** — another pre-defined global edit.
- [ ] **Section dividers (per category tag in config)**.
- [ ] **Source-Doc name + page reference in slide footer**.
- [ ] **`--dry-run` flag** for safe preview.

### Future consideration (v2+)

- [ ] **Custom user-supplied edit operations** (raw `batchUpdate` template, power-user feature).
- [ ] **Multi-level TOC** (categories → recipes).
- [ ] **PDF export from the CLI** (for CI / scripted builds).
- [ ] **Alphabetical recipe index**.
- [ ] **Per-recipe author/byline** (from Doc metadata or a `meta.json`).
- [ ] **Recipe re-order via CLI** (`docbuilder reorder --from <id> --to-position N`).
- [ ] **Local image cache** (download once, re-upload only on change).
- [ ] **Auto-retry on transient 429/5xx with exponential backoff**.
- [ ] **Watch folder mode** (if use case grows beyond a single user).

---

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---|---|---|---|
| Google OAuth auth | HIGH | LOW | **P1** |
| List Docs from folder | HIGH | MED | **P1** |
| Parse Doc → IR (text + headings + lists) | HIGH | MED | **P1** |
| Create Slides deck + add slides | HIGH | MED | **P1** |
| Re-embed images | HIGH | MED | **P1** |
| Book-sized page dimensions | HIGH | LOW | **P1** |
| Cover slide | HIGH | LOW | **P1** |
| TOC slide (title + page number) | HIGH | MED | **P1** |
| Master template (hardcoded v1) | HIGH | MED | **P1** |
| One-command end-to-end build | HIGH | LOW | **P1** |
| Persist IR to disk | MED | MED | **P2** |
| `update` command (incremental) | HIGH | MED | **P2** |
| YAML template | MED | MED | **P2** |
| `add-footer` global edit | MED | LOW | **P2** |
| `swap-font` global edit | MED | LOW | **P2** |
| Section dividers | MED | MED | **P2** |
| Source-Doc footer reference | MED | LOW | **P2** |
| `--dry-run` | MED | LOW | **P2** |
| Auto-retry on 429/5xx | MED | LOW | **P2** |
| Local image cache | MED | MED | **P3** |
| Custom user-supplied edit ops | LOW | HIGH | **P3** |
| Multi-level TOC | LOW | MED | **P3** |
| PDF export from CLI | LOW | MED | **P3** |
| Alphabetical recipe index | LOW | HIGH | **P3** |
| Per-recipe byline | LOW | LOW | **P3** |
| Recipe re-order CLI | LOW | MED | **P3** |
| Watch folder mode | LOW | MED | **P3** |

**Priority key:**
- **P1** — Must have for launch. Without these, the tool is either non-functional or fails its success metric ("one-command end-to-end conversion with correct TOC and no manual cleanup of structure").
- **P2** — Should have, add as soon as core works. The single highest-leverage P2 is `update` (because the user's stated workflow is iterative editing of recipes).
- **P3** — Nice to have. Don't start P3 work until at least one cookbook has been built with the P1+P2 set.

---

## Competitor Feature Analysis

| Feature | Blurb BookWright | Atticus | DocBuilder (our plan) |
|---|---|---|---|
| Recipe source | User-authored, in BookWright's editor | User-authored, in Atticus's editor | User-authored, in **Google Docs** (existing) |
| Layout editor | WYSIWYG desktop app | WYSIWYG desktop app | **Google Slides UI** (post-tool) |
| Auto TOC | ✓ | ✓ (chapters/themes) | **✓** (single TOC slide, v1) |
| Master template / themes | ✓ (multiple built-in + custom) | ✓ (17 templates, 1200+ combos) | **✓** (hardcoded v1, YAML v1.x) |
| Smart image handling | ✓ (auto-retouch, scale, crop) | Basic | **Re-embed only** (no auto-crop) |
| Text flow (auto-fit to frame) | ✓ | ✓ | **—** (let Slides handle) |
| Global find/replace / font swap | ✓ | ✓ | **✓** (via Slides API `replaceAllText` + `UpdateTextStyleRequest`) |
| Page numbers | ✓ | ✓ (per chapter) | **✓** (from slide position) |
| Section dividers (per category) | ✓ | ✓ (chapter themes) | **P2** |
| Re-runnable build | n/a (live editor) | n/a (live editor) | **✓** (`update` command, v1.x) |
| Batch ingest from many source files | ✗ | ✗ | **✓** (the whole point) |
| Export to PDF for print | ✓ | ✓ | **✓** (user does in Slides; optional CLI export in v2) |
| Book selling / distribution | ✓ (Blurb Bookstore, Amazon, Ingram) | ✗ | **—** (out of scope) |
| Self-hostable | ✗ | ✗ | **✓** (local CLI) |
| Cost | Free tool, pay for printing | $147 one-time | **Free** (Google API quotas) |

**Our positioning:** we don't compete with BookWright/Atticus on the layout editor — we use Slides for that. Our competitive surface is **batch ingestion from many existing Docs + re-runnable updates + free / self-hosted**. BookWright/Atticus force you to author inside their tool. DocBuilder meets the user where they already write (Google Docs) and where they want to do final polish (Google Slides). The cost and convenience difference is the moat.

---

## Sources

- **Authoritative (HIGH confidence)** — Google Workspace official docs:
  - [Google Docs API — Structure of a Google Docs document](https://developers.google.com/workspace/docs/api/concepts/structure) (Doc body / paragraph / text-run / inline-image model)
  - [Google Docs API — Document](https://developers.google.com/workspace/docs/api/concepts/document) (resource model, get/list workflows)
  - [Google Slides API — Create and manage presentations](https://developers.google.com/workspace/slides/api/guides/presentations) (deck creation, Drive folder coordination, copying)
  - [Google Slides API — `presentations.batchUpdate`](https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations/batchUpdate) (the single canonical mutation entrypoint)
  - [Google Slides API — Add images to a slide](https://developers.google.com/workspace/slides/api/guides/add-image) (image limits, public-URL requirement, workarounds)
  - [Google Slides API — Merge data into a presentation](https://developers.google.com/workspace/slides/api/guides/merge) (`replaceAllText`, `replaceAllShapesWithImage` — the global-edit pattern)
  - [Google Docs Editors Help — Title, heading, or table of contents](https://support.google.com/docs/answer/116338) (Doc-side TOC support; we don't use it — we build the TOC in Slides)
  - [Google Workspace — apps-script-samples/slides](https://github.com/googleworkspace/apps-script-samples/tree/main/slides) (official samples: translate, progress bars, image slides)
  - [tanaikech/DocsServiceApp](https://github.com/tanaikech/DocsServiceApp) (illustrative Apps Script library; shows the kind of "compensate-for-API-gaps" features, e.g. custom page-size creation)

- **MEDIUM confidence** — sampled competitor sites (current at fetch date 2026-07-18):
  - [Blurb BookWright](https://www.blurb.com/bookwright)
  - [Blurb — Make Your Own Cookbook](https://www.blurb.com/cookbooks)
  - [Atticus](https://www.atticus.io/)

- **LOW confidence / Gaps**:
  - Direct open-source `docs → slides` tools — local web search returned 0 results; GitHub search surfaced a `mdesilva/DocSendDownloader` (not relevant) and the general `apps-script-samples/slides` directory. The OSS landscape for "Google Docs to Google Slides" as a programmatic converter appears sparse; most users use Apps Script one-offs.
  - Detailed pitfalls in image handling under the "public URL" constraint — partially covered by Slides API docs; deeper analysis belongs in `PITFALLS.md`.

---

*Feature research for: DocBuilder (Google Docs → Google Slides recipe-book conversion tool)*
*Researched: 2026-07-18*
