# Project Research Summary

**Project:** DocBuilder (Google Docs → Google Slides recipe-book conversion CLI)
**Domain:** Document-to-presentation conversion tooling, single-user local CLI
**Researched:** 2026-07-18
**Confidence:** HIGH

## Executive Summary

DocBuilder is a **single-process, locally-run Python CLI** that ingests many Google Docs, parses each into a recipe-shaped intermediate representation (IR), then renders one Google Slides deck from that IR with a TOC, cover, consistent typography, and idempotent re-runs. The recommended stack is **Python 3.11+ with `google-api-python-client` + Typer + Pydantic v2 + `uv`**, authenticated via **OAuth user (Desktop app) flow** — *not* a service account, because the user is the principal of both the source Docs and the destination Slides deck, and a service account would force per-Doc sharing or Workspace delegation. The single most consequential technical decision is the **two-stage image pipeline**: Slides `createImage` needs a publicly fetchable URL, so inline Doc images must be downloaded, optionally downscaled (Slides enforces both 50MB and 25MP caps), uploaded to the user's own Drive, and then referenced by URL.

The dominant risk in this project is **non-idempotency**. If the tool re-creates slides on every run, the user's manual layout polish is destroyed within two runs, which kills the "tool-assisted, not tool-replaced" workflow the user is buying. The mitigation is the **IR + manifest pattern** (`Recipe` IR keyed by `(docId, revisionId)`, plus a manifest mapping `recipeId → slideObjectId`) that lets the Slide Writer reconcile each run against live state and emit only the minimum diff. The second-tier risk is **Google API quota exhaustion** (60 writes/min/user on Docs; per-user Slides caps are lower than per-project) — mitigated by `batchUpdate` (≤50 requests per batch), exponential backoff with jitter, and a per-Doc pacing delay. The third-tier risk is the **print-fidelity gap** (Slides is a projection tool, not a print tool) — mitigated by setting book-trim page size at the deck level, using Google-standard fonts, and post-processing the exported PDF for bleed/PDF-X if a real print shop is in scope.

How do experts build it? Within the Google Workspace ecosystem the answer is clear: `google-api-python-client` + an IR-mediated pipeline + `presentations.batchUpdate` as the only mutation entrypoint. Outside that ecosystem (Blurb BookWright, Atticus), the workflow is "author in a WYSIWYG desktop app" — which is exactly the friction DocBuilder is designed to *not* replicate. DocBuilder's competitive surface is batch ingest from existing Google Docs + re-runnable updates + free/self-hosted, not layout polish (which still happens in the Slides UI).

## Key Findings

### Recommended Stack

[Full detail in `STACK.md`]

DocBuilder is **Python-first**. The Google Workspace Python quickstart and the Slides API guides are written against `google-api-python-client`, which is the only first-party Python SDK; Google's "Cloud client libraries" do not exist for Docs/Slides. The rest of the stack is the modern Python defaults: `uv` for project/dep management (replaces `pip`+`venv`+`pip-tools`), Typer for the CLI (Click is vendored since Typer 0.26.0 — do *not* declare `click` as a separate dep), Rich for progress/tables, Pydantic v2 for the typed IR, Pillow (optional) for image downscale, and `vcrpy`/`respx` for recorded-HTTP tests. The CLI runs locally against the user's own Google account via `InstalledAppFlow.run_local_server(port=0)`; the tool persists `token.json` in `~/.config/docbuilder/` with 0600 perms and uses three minimum scopes: `documents.readonly`, `presentations`, and `drive.file` (not full `drive` — principle of least privilege).

**Core technologies:**
- **Python 3.11+** — required by `google-auth` 2.56, Pydantic 2.13, Typer 0.27; 3.12 is the sweet spot
- **`google-api-python-client` 2.198.x** — only official Google SDK for Docs/Slides; "in maintenance mode" but still supported
- **`google-auth-oauthlib` 1.4+** — provides `InstalledAppFlow` for the Desktop OAuth dance
- **Typer 0.27+** — type-hint CLI with auto-completion; do not pin `click` separately
- **Pydantic 2.13+** — typed IR with `model_dump_json()` for cache serialization
- **`uv` 0.11+** — single tool for project init, dep resolution, lockfile, and script execution
- **Pillow 12+ (optional)** — image downscale when a phone photo exceeds 25MP

### Expected Features

[Full detail in `FEATURES.md`]

**Must have (P1 — table stakes for "one-command end-to-end"):**
- OAuth user authentication (Desktop flow) with `documents.readonly` + `presentations` + `drive.file` scopes
- List and select recipe Docs from a source Drive folder by ID
- Parse a Doc into a typed IR (title, body sections, lists, inline images, formatting hints, Doc ID/name)
- Create a new Slides deck at **book-trim page size** (e.g. 6×9 in, 8.5×11, A4) — not default 16:9
- Add **one slide per recipe** populated from the IR, with **re-embedded images**
- Auto-generate a **cover slide + TOC slide** with hyperlinks to recipe slides
- Apply a **master template** (typography, color palette) — v1 may be hardcoded
- One CLI command runs the whole pipeline
- Credentials handled securely (never committed, `0600` perms on token)

**Should have (P2 — competitive differentiators, ship after P1 lands):**
- **Persist IR to disk** keyed by `(docId, revisionId)` — enables cheap re-renders
- **`docbuilder update`** — incremental rebuild that diffs against the manifest and only touches changed/new/deleted recipes
- **YAML-configurable master template** (font, color, cover image)
- **Global edit commands**: `docbuilder edit add-footer "..."`, `swap-font --from Roboto --to Playfair`
- **Section dividers** (per category tag in book config)
- **Source-Doc footer reference** (e.g. "from `brownies.docx`")
- **`--dry-run` flag** for safe preview
- **Auto-retry on 429/5xx** with exponential backoff

**Defer (v2+ — not essential for launch):**
- Custom user-supplied edit operations (raw `batchUpdate` templates)
- Multi-level TOC (categories → recipes)
- PDF export from CLI (`Drive.Files.export`)
- Local image cache (download once, re-upload only on change)
- Recipe reorder via CLI
- Per-recipe byline / alphabetical index
- Watch-folder mode
- Any non-Slides export (ePub, ODF, PowerPoint)

**Explicitly out of scope (anti-features):**
- Recipe-NLP ("auto-detect Ingredients vs Steps") — defers to user convention
- Auto-crop, color-correct, retouch images
- Web UI / WYSIWYG preview
- Multi-user / SaaS
- Real-time collaboration
- ePub/Kindle export
- Direct print-shop integration (Blurb, Ingram)

**Positioning vs Blurb BookWright / Atticus:** DocBuilder does not compete on layout polish. It competes on **batch ingest from existing Docs + re-runnable updates + free/self-hosted**. Both Blurb and Atticus force you to author *inside* their tool; DocBuilder meets the user where they already write (Google Docs) and where they already polish (Google Slides UI).

### Architecture Approach

[Full detail in `ARCHITECTURE.md`]

The architecture is a **linear pipeline with one re-entrant edit path**: `Auth → Doc Ingestor → Doc Parser (→ IR) → IR Cache → Layout Engine → Slide Writer → Drive (output deck) → Manifest`, with a side-branch for `Edit Engine` that runs targeted `batchUpdate` against an existing presentation. State is split between **local disk** (`.cache/docbuilder/{ir,images,manifests}/`) and **Google Drive** (source Docs, source images, output deck, a per-deck image-hosting folder). The IR is the **only data structure that crosses the API boundary** and is the single source of truth (one-way flow Docs → IR → Slides; never Slides → IR). Re-runs are **idempotent** because the Slide Writer reconciles each `SlidePlan` against the live presentation via the manifest, emitting the minimum diff. Every element the tool creates carries a **semantic `objectId`** derived from `(role, recipeId, index)` so the Edit Engine can target it without scanning by position.

**Major components:**
1. **Auth Manager** — `InstalledAppFlow` OAuth, token persistence, `get_credentials(scopes)` is the only public surface
2. **Doc Ingestor** — `drive_listing.py` (list folder, capture `revisionId`) + `doc_fetcher.py` (cache by `(docId, revId)`) + `image_downloader.py` (download inline image bytes via `contentUri`)
3. **Doc Parser + IR** — pure function `Document → Recipe`; the only exhaustively unit-testable stage (no API mocks needed)
4. **Layout Engine** — `Recipe[] → SlidePlan` (cover, body slides, TOC plan) with master template + page-number computation
5. **Slide Writer** — `SlidePlan → batchUpdate`; idempotent re-apply on existing slides via manifest; uploads images to a tool-owned Drive folder
6. **Edit Engine** — targeted `batchUpdate` for style-only edits; IR-mutate → re-render for content edits
7. **State / Cache** — `.cache/docbuilder/{ir,images,manifests}/`; the manifest is the Edit Engine's only input to resolve semantic roles to live `objectId`s

**Key architectural decisions already locked:**
- Build, don't stream: IR-mediated pipeline (not Doc→Slide streaming)
- Batches ≤50 requests (well under 60 writes/min/user Docs quota)
- Always pass `WriteControl.requiredRevisionId` after the first run (prevents lost writes if the user is editing the deck between runs)
- Use `includeTabsContent=true` when reading Docs (multi-tab Docs are common)
- Use `fields=` masks on Docs `get` (Document JSON can be enormous)
- Images go through Drive (not direct upload via `contentUri` — that URL is short-lived and auth-bearing)

### Critical Pitfalls

[Top 10 detailed in `PITFALLS.md`]

1. **Re-running the tool nukes the user's manual slide edits** — Slides API has no merge primitive; default "regenerate from IR" is destructive. **Avoid:** persist IR + manifest, diff against `(docId, revisionId)`, only touch changed recipes, leave unchanged slides alone, regenerate TOC at the end of every run. *Address in:* state / re-runnability phase. **This is the #1 adoption-killer if shipped wrong.**

2. **Google API quota exhaustion (per-user, not just per-project)** — Docs write is 60/min/user, Slides expensive reads are 250/min/user. A 50-recipe batch that runs "as fast as possible" hits 429 within seconds. **Avoid:** exponential backoff with jitter (`min(2^n + random_ms, 64s)`, jitter up to 1000ms), `batchUpdate` to coalesce mutations, 250-500ms pacing between Docs reads, friendly progress output. *Address in:* auth + ingest phase (build the backoff before the first batch).

3. **Inline image size limits are AND, not OR** — Slides enforces both 50MB *and* 25MP. A 48MP phone photo at 4MB will be rejected as `INVALID_ARGUMENT: The provided image is too large`. **Avoid:** download to local, verify `width*height ≤ 25_000_000`, downscale to ~2400px on long edge, convert WebP/HEIC/AVIF to PNG/JPEG/GIF, then upload to Drive. *Address in:* parser/IR phase.

4. **Auth posture wrong for personal use** — Service account for a personal Drive is a dead end (the SA has its own Drive the user can't see). OAuth user requires `access_type=offline` + `prompt=consent` to get a refresh token, and the OAuth consent screen must be **published** or refresh tokens expire in 7 days. **Avoid:** OAuth user (Desktop) with `drive.file` (not full `drive`), publish the consent screen, store `token.json` at `0600`. *Address in:* setup phase.

5. **TOC page numbers are slide positions, not real printed page numbers** — Slides' `slide_number` placeholder is the slide index, not the PDF page number. Hardcoding "page 23" into a TOC breaks the moment the user reorders in Slides. **Avoid:** generate the TOC as a regular text table on every run, regen on every re-run, and post-process the exported PDF with `pypdf`/`qpdf` if true PDF page numbers are required. *Address in:* TOC + output phase.

6. **`batchUpdate` atomicity hides partial-failure bugs** — a 200-request batch where request #137 fails gives you an empty error with no indication of which request failed. **Avoid:** build requests in named groups (`createSlideReqs`, `insertTextReqs`, `insertImageReqs`); each group is its own `batchUpdate`; keep batches ≤50; add `--dry-run` that dumps request JSON; log `replies[]` indices. *Address in:* output phase.

7. **The Docs→IR transform is lossy and silently drops information** — tables, footnotes, smart chips, comments, equations, page breaks, tab characters, image alt text are all easy to lose. **Avoid:** design the IR for v10 (include fields for tables/footnotes/alt-text even if unused), fail loudly on unhandled elements (not silently), run a "doc round-trip" test on 10-20 real recipe docs before shipping. *Address in:* parser/IR phase.

8. **Recipe content is messy and the parser will not survive the first 10 recipes** — "1/2 cup" vs "½ cup", "tbsp" vs "tbs", Unicode fractions, two "Ingredients" sections, photos above the title, sub-recipe references. **Avoid:** keep the IR generic (heading list, paragraph list, image list, table list), do **not** auto-detect Ingredients/Steps (project explicitly defers this), surface a "structure report" per recipe so the user sees what was found, never auto-convert units or fractions. *Address in:* parser/IR phase + output template.

9. **Print export through Slides silently breaks print fidelity** — no bleed, no PDF/X, sRGB not CMYK, custom fonts may not embed in the PDF, 16:9 default is wrong for books, "File > Download as PDF" uses slide dimensions (overflow escapes the page). **Avoid:** set page size to book trim at deck level, bake a 3mm safety margin into templates, stick to Google-standard fonts (Roboto, Lora, Merriweather, Playfair Display), post-process the PDF for bleed/PDF-X if a print shop is in scope, test on actual paper. *Address in:* print/export phase (last).

10. **Hidden pitfalls in the Slides element model (placeholders vs text frames)** — writing the title into a free-floating text box (vs. a `TITLE` placeholder) breaks the user's "edit the master font and watch everything update" promise. `replaceAllText` is a silent no-op on placeholders that span a formatting boundary. **Avoid:** use real placeholders (`CreateSlideRequest.slideLayoutReference.predefinedLayout = 'TITLE_AND_BODY'`), target the placeholder's `objectId` for recipe content, validate custom fonts in both Slides web view and PDF export. *Address in:* output phase.

## Implications for Roadmap

Based on research, the build order follows the **data dependency chain**: each phase produces a working, testable artifact that the next phase builds on. The first three phases form a minimal "I can render one recipe"; later phases add multi-recipe batching, styling, TOC, edits, and polish. This ordering aligns with both `ARCHITECTURE.md`'s suggested build order and the pitfall-to-phase mapping in `PITFALLS.md`.

### Phase 1: Auth + Workspace Shell

**Rationale:** Every other phase needs credentials. Doing auth last means re-doing every test. The `InstalledAppFlow` pattern, scope selection, and token persistence are also the foundation that prevents Pitfall #3 (auth posture) and Pitfall #1 (quota exhaustion — backoff middleware is built here so all later calls inherit it).
**Delivers:** `docbuilder auth login` opens browser, persists `token.json` at `0600`; `docbuilder whoami` prints account + scopes; `auth/clients.py` builds Drive/Docs/Slides service objects on demand; `util/retry.py` provides exponential-backoff middleware used by every subsequent phase.
**Addresses features:** INGEST-01 (auth), OPS-01 (CLI shell), OPS-02 (secure credential handling).
**Implements architecture:** `auth/` module — the only place that touches OAuth.
**Avoids pitfalls:** #1 (quota backoff), #3 (auth posture), and the security mistakes around `token.json` perms + scope creep.
**Stack elements used:** `google-auth-oauthlib`, `google-auth`, Typer (for the `auth` subcommand), `python-dotenv` (for `CLIENT_ID`/`CLIENT_SECRET`).

### Phase 2: Doc Ingestor (Read-Only)

**Rationale:** Validates Drive API access without committing to any output format. Gives a quick "I can see my recipes" win and proves out the `revisionId`-based change detection that's the linchpin of idempotent re-runs (Pitfall #4).
**Delivers:** `docbuilder list <folder_id>` prints recipes with `(docId, name, modifiedTime, revisionId)`; caches Drive listing locally; `ingest/doc_fetcher.py` fetches a single Doc's JSON with `?fields=...` mask and `includeTabsContent=true`.
**Addresses features:** INGEST-01 (list Docs from folder), the foundation for INGEST-04 (batch conversion).
**Implements architecture:** `ingest/drive_listing.py` + `ingest/doc_fetcher.py`.
**Avoids pitfalls:** #1 (re-runnability foundation via `revisionId` capture), #7 (uses `fields=` masks to keep Document JSON manageable).
**Stack elements used:** `google-api-python-client` (Drive + Docs), Pydantic v2 (typed `DocRef` model).

### Phase 3: Doc Parser + Intermediate Representation

**Rationale:** The IR is the *only* part of the system that's exhaustively unit-testable without mocks. Building it in isolation makes Phase 4 a one-evening integration instead of a week-long mystery. The IR also enforces the "design for v10, not v1" rule (Pitfall #7) — even unused fields for tables/footnotes/alt-text are present from day one.
**Delivers:** `docbuilder parse <docId>` fetches a Doc, emits the typed `Recipe` IR, prints it, and persists the IR JSON to `.cache/docbuilder/ir/<docId>__<revId>.json`. Unit tests cover: title extraction, heading preservation, list flattening (with nesting), inline-image extraction (with alt text + dimensions), table extraction, text formatting (bold/italic/underline/links), tab/soft-break handling, the structured "fail loudly on unhandled element" path.
**Addresses features:** INGEST-02 (parse to IR), INGEST-03 (preserve images + basic formatting), the foundation for everything downstream.
**Implements architecture:** `ir/models.py` (Pydantic models: `Recipe`, `Section`, `Block`, `TextRun`, `Image`, `StyleHint`), `ir/parser.py` (pure function), `ir/serializer.py` (JSON).
**Avoids pitfalls:** #7 (lossy transform — design for v10), #8 (messy recipe content — generic IR, no Ingredients/Steps auto-detection), #2 (image dimensions captured in the IR so the downscale check is centralized).
**Stack elements used:** Pydantic v2 (`BaseModel` + `model_dump_json()`), pytest with golden JSON fixtures.
**Research flag:** **NEEDS deeper research during planning** — the section-role heuristic ("Ingredients" vs "Steps" via exact heading match, case-insensitive) is a v1 placeholder. If user convention turns out to be more varied, the heuristic needs a small research spike.

### Phase 4: Layout Engine + Slide Writer (Single Recipe) + Image Pipeline

**Rationale:** Multi-recipe batching is the single-recipe path + a loop. If single-recipe doesn't work, batching won't either. This phase also proves the **two-stage image pipeline** end-to-end (Pitfall #2): download `contentUri` → downscale if >25MP → upload to per-deck Drive folder → reference by `webContentLink` in `CreateImageRequest`. Book page size is set on the presentation at create time (Pitfall #9 — set once, not per-slide).
**Delivers:** `docbuilder render <docId>` produces a 1-slide deck with the right page dimensions, real placeholders (not free-floating text boxes), one image inserted via the two-stage pipeline. Validates `presentations.create` + first `batchUpdate` + image upload to Drive. Builds `.cache/docbuilder/manifests/deck.json` with the first `recipeId → objectId` mapping.
**Addresses features:** OUT-01 (one slide per recipe — single-recipe instance), the foundation for OUT-03 (layout consistency) and OUT-04 (master template).
**Implements architecture:** `layout/engine.py`, `layout/cookbook.py`, `render/slide_writer.py`, `render/image_uploader.py`, `render/batch_builder.py`. First cut at `render/idempotency.py` (compare live presentation state against the plan).
**Avoids pitfalls:** #2 (image downscale + format conversion), #9 (named request groups, not one giant batch), #10 (real placeholders, not free text boxes), #4 (manifest is the seed for future state diff).
**Stack elements used:** `google-api-python-client` (Slides), Pillow (downscale), `google-auth-httplib2` (transitive).
**Research flag:** **NEEDS deeper research during planning** — Drive image-hosting permission scope, `webContentLink` vs `thumbnailLink` for the `CreateImageRequest.url` slot, and confirmation that Drive-hosted images are *copied* (not referenced) into the Slides presentation so deleting the source Drive file later doesn't break the deck.

### Phase 5: Multi-Recipe Batch + Cover + Master Template

**Rationale:** With single-recipe rendering proven, multi-recipe is mostly orchestration: a loop, a counter, and stable `objectId` generation. The cover slide is what makes a Slides deck *book-shaped*; without it the user's mental model of "this is a book" never lands. The master template is the foundation that Pitfall #10 (placeholder-vs-textbox) protects against — getting it right here means every later edit propagates correctly.
**Delivers:** `docbuilder build <folder_id>` produces a deck with cover, body slides in folder order, consistent typography from the master template. The master is v1 hardcoded (single theme), with the seam to swap in a YAML template later. `recipeId` is `docId` (or a user-supplied slug override) — stable across re-runs. Per-element `objectId`s follow the `title_<recipeId>` / `body_<recipeId>_<idx>` / `img_<recipeId>_<idx>` convention.
**Addresses features:** OUT-01 (one slide per recipe at scale), OUT-03 (layout consistency), OUT-04 (master template — v1 hardcoded), OPS-01 (one-command end-to-end).
**Implements architecture:** Full multi-recipe orchestration. `render/batch_builder.py` chunks into ≤50-request `batchUpdate` calls. `state/manifest.py` is hardened.
**Avoids pitfalls:** #9 (batch chunking), #10 (real placeholders), #1 (pacing between Docs reads). Re-runnability is *not* yet solved (still destroys user edits) — that's Phase 7.
**Stack elements used:** All of Phase 4 plus jinja2 for the master template strings.

### Phase 6: TOC + Page Numbers

**Rationale:** TOC depends on having slides with stable page numbers, which depends on the master template from Phase 5. This phase is also the first time the user sees a working end-to-end "open the deck and it has a TOC" — the single moment that demonstrates the value of the whole tool.
**Delivers:** TOC slide auto-generated with recipe title (linked to its slide via `slideLink`), category (if section dividers present), and current slide position. The TOC is part of every build's `SlidePlan` and is regenerated on every re-run. `slide_number` placeholders are used for in-slide page references, with documentation that these are slide positions, not PDF page numbers.
**Addresses features:** OUT-02 (auto-generated TOC).
**Implements architecture:** `layout/toc.py`, hook in `render/slide_writer.py` for TOC slide generation at the front of the deck.
**Avoids pitfalls:** #5 (TOC is regenerated every run; page numbers are slide positions, explicitly documented), #4 (TOC re-render is a delta operation, not a deck destroy).
**Research flag:** **NEEDS brief verification during planning** — Slides `slideLink` relation type and the exact `batchUpdate` request shape for TOC entries.

### Phase 7: Edit Engine + State Diff (Re-runnability)

**Rationale:** This is the phase that makes the tool a daily-use tool instead of a one-shot generator. Without idempotent re-runs, every re-run destroys the user's manual layout work — the #1 adoption-killer (Pitfall #4). The Edit Engine is the most complex code in the system (semantic IDs, manifest lookup, narrow `batchUpdate`); it has to come after the read/write model is proven.
**Delivers:** `docbuilder update` — incremental rebuild that diffs `(docId, currentRevisionId)` against the manifest, re-parses only changed/new/deleted recipes, leaves unchanged recipes' slides alone, regenerates TOC at the end. `docbuilder edit add-footer "..."` and `docbuilder edit swap-font --from Roboto --to Playfair` — targeted style-only edits via narrow `batchUpdate` that preserve all user hand-edits. The Edit Engine reads the manifest, never re-parses unless the edit is content-level.
**Addresses features:** EDIT-01 (global edits without re-ingest), EDIT-02 (edits target the existing deck, preserve manual work), the v1.x feature `docbuilder update` (incremental rebuild).
**Implements architecture:** `edit/engine.py`, `edit/commands.py`, `edit/targets.py`, full `render/idempotency.py` reconcile logic.
**Avoids pitfalls:** #4 (the #1 pitfall, addressed head-on), #6 (named request groups for style edits).
**Research flag:** **NEEDS brief verification during planning** — `UpdateTextStyleRequest` with `objectId` filters + correct `range.startIndex`/`endIndex` math against the live shape's text (errors here silently no-op).

### Phase 8: State Hardening + PDF Export + Print Prep

**Rationale:** The only phase that depends on Slides → PDF export semantics (page size, bleed, color profile, font embedding). Most of that happens in the Slides UI anyway, so this phase is mostly a 30-line `files.export` call with `application/pdf` plus documented post-processing instructions.
**Delivers:** `--pdf` flag on `docbuilder build` calls `Drive.Files.export(fileId, 'application/pdf')` and writes the PDF to local disk. README documents: book-trim page size already set in Phase 4, safety margin in templates, font choice to stick to Google standard fonts, optional post-processing with `pypdf`/`qpdf`/`ghostscript` for bleed and PDF/X-1a conversion. Idempotent re-runs are stress-tested (`--force-regenerate` flag for "I broke it, start over"). Token persistence is verified across the 7-day OAuth testing window.
**Addresses features:** PRINT-01 (book-sized output), PRINT-02 (documented export path), the v1.x feature `--dry-run` (final polish).
**Implements architecture:** `state/cache.py` hardening (atomic writes, file locking if multi-process ever happens), final manifest schema bump.
**Avoids pitfalls:** #6 (print fidelity), #3 (verify refresh token survives 8+ days — i.e. consent screen is published).
**Research flag:** **NEEDS brief verification during planning** — exact `Drive.Files.export` semantics for Slides, the page-size and font-fallback behavior of the PDF export, and whether `--force-regenerate` should `deleteSlide` the entire deck or surgically diff against a known-good manifest.

### Phase Ordering Rationale

- **Auth first** — every other phase needs credentials; the backoff middleware built here is inherited by all later calls.
- **Read-only ingestor before any slide work** — proves Drive API access without committing to output format; gives a quick win.
- **Parser + IR in isolation** — the only exhaustively unit-testable stage. Building it standalone makes Phase 4 a one-evening integration.
- **Single-recipe render before multi-recipe** — multi-recipe is single-recipe + a loop. Bugs in single-recipe compound in multi-recipe.
- **Cover + master before TOC** — TOC depends on having slides with page numbers, which depends on the master being applied.
- **Edit engine after TOC** — the most complex code in the system; needs the read/write model proven first.
- **Print export last** — the only phase that depends on Slides → PDF export semantics; most of it happens in the Slides UI anyway.

### Research Flags

Phases likely needing deeper research during planning (`/gsd-plan-phase --research-phase <N>`):

- **Phase 3 (IR):** the section-role heuristic ("Ingredients"/"Steps" via exact heading match) is a v1 placeholder. If user convention is varied, this needs a small research spike. **MEDIUM priority** — the placeholder is acceptable for v1 if documented.
- **Phase 4 (Render):** Drive image-hosting details (permission scope, `webContentLink` vs `thumbnailLink`, copy-vs-reference behavior). **MEDIUM-HIGH priority** — the two-stage image pipeline is the load-bearing technical decision; the exact permission sharing scope for the tool-owned folder needs a real-Credentials test in this phase.
- **Phase 5 (Master):** Slides master/layout JSON schema if we want to author a master programmatically (vs. referencing a `masterId` from a hand-authored deck in the Slides UI). **LOW priority** — the recommended path is to hand-author in UI and store the `masterId` in config.
- **Phase 6 (TOC):** Slides `slideLink` relation type and the exact `batchUpdate` request shape for TOC entries. **LOW priority** — well-documented in the Slides API guide.
- **Phase 7 (Edit):** `UpdateTextStyleRequest` with correct `range.startIndex`/`endIndex` math against live shape text (errors silently no-op). **MEDIUM priority** — well-documented but easy to get wrong; needs a careful test.
- **Phase 8 (PDF):** exact `Drive.Files.export` semantics for Slides, page-size and font-fallback behavior, post-processing pipeline for bleed/PDF-X. **MEDIUM priority** — most users will do `File > Download as PDF` themselves; the CLI export is a convenience.

Phases with well-documented patterns (skip research-phase):

- **Phase 1 (Auth)** — `InstalledAppFlow.run_local_server()` is documented identically in both the Python Docs quickstart and the Python Slides quickstart (refreshed 2026-06-30). No novel research needed.
- **Phase 2 (Ingestor)** — Drive `files.list` with a folder filter and Docs `documents.get` are the most common Google Workspace API calls. Standard.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | **HIGH** | All version numbers verified against PyPI on 2026-07-18; OAuth Desktop flow documented identically in two official Google quickstarts (refreshed 2026-06-30). The Typer-vendors-Click footgun is documented in Typer's own PyPI description. |
| Features | **HIGH on Stack/Architecture, MEDIUM on competitor analysis, LOW on open-source "doc-to-deck" landscape** | Stack/architecture facts cite official Google docs verbatim. Blurb/Atticus are sampled (current at fetch date), not deeply analyzed. The OSS landscape for "Google Docs → Google Slides" converters is sparse — local web search returned 0 relevant results; most users use one-off Apps Scripts. |
| Architecture | **HIGH on API surface / quotas / image handling, MEDIUM on recommended layering** | All API claims (quotas, limits, `batchUpdate` semantics, `WriteControl`, `contentUri` TTL) are verifiable against the linked Google documentation. The "hybrid edit path" (style-only via targeted `batchUpdate` vs content via IR-mutate + re-render) is the most opinionated call — well-supported but a fallback (all-`batchUpdate` or all-IR-mutate) is documented if it proves fragile. |
| Pitfalls | **HIGH** | All ten critical pitfalls cite official Google documentation, community war stories (sourcetodocs, StackOverflow), and the official Slides API guides. The Docs/Slides API quotas and limits are quoted from the official limits pages. |

**Overall confidence: HIGH** — the research is sufficient to proceed to roadmap creation and requirements definition. The remaining gaps are tactical (specific permission scopes, exact request shapes) and are best resolved during per-phase planning, not during upfront research.

### Gaps to Address

These gaps were identified during research and should be flagged for validation during planning/execution rather than blocking roadmap creation:

- **Drive image hosting permission scope:** the exact permission required for the tool-owned Drive image folder so the Slides service can fetch the image. The recommended path is `drive.file` (files the app creates) with the uploaded images' `webContentLink` set to "anyone with the link can view" — but the exact `permissions.create` payload needs verification. *Handle during:* Phase 4 planning.
- **Copy-vs-reference image behavior:** Google's docs say Drive-hosted images in `createImage` are *copied* into the Slides presentation, but historical community reports vary. *Handle during:* Phase 4 — a real-Credentials test with a delete-the-source-file-after-build.
- **OAuth billing/quota enablement:** whether the Slides API requires billing to be enabled on the Google Cloud project, or if the free quota is enough. Phase-specific research on a small test project is recommended. *Handle during:* Phase 1 — first test run.
- **Master template authoring approach:** hand-author in the Slides UI and store `masterId` in config (recommended) vs. author programmatically via the layouts/masters API. *Handle during:* Phase 5 — confirmed at design time.
- **Image hosting folder location:** fixed "DocBuilder" folder in the user's Drive vs. one folder per generated deck (under the deck's containing folder). Recommended: one per deck, so deleting the deck deletes its images. *Handle during:* Phase 4 — design decision in the `image_uploader` module.
- **Concurrent CLI runs:** assume single-user / one process at a time (recommended for v1) or add file locking on `manifest/deck.json`? *Handle during:* Phase 5 — defer locking until a concrete multi-process need appears.
- **The section-role heuristic in the IR:** v1 uses exact heading match (case-insensitive) for "Ingredients", "Steps", "Method", "Notes". If user convention turns out to be more varied, the heuristic needs a small research spike. *Handle during:* Phase 3 — design the IR to make this swappable.

## Sources

### Primary (HIGH confidence — official Google documentation)

- [Google Docs API — Structure of a Google Docs document](https://developers.google.com/workspace/docs/api/concepts/structure) — Doc body / paragraph / text-run / inline-image model
- [Google Docs API — Document](https://developers.google.com/workspace/docs/api/concepts/document) — resource model, get/list workflows
- [Google Docs API — Reference: `documents.get`](https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/get) — `includeTabsContent`, `fields` mask, `revisionId`
- [Google Docs API — Usage limits](https://developers.google.com/workspace/docs/api/limits) — 60 writes/min/user, 3000 reads/min/user
- [Google Docs API quickstart (Python)](https://developers.google.com/docs/api/quickstart/python) — `InstalledAppFlow.run_local_server(port=0)` pattern
- [Google Slides API — Create and manage presentations](https://developers.google.com/workspace/slides/api/guides/presentations) — `presentations.create`, deck folder coordination
- [Google Slides API — `presentations.batchUpdate`](https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations/batchUpdate) — `WriteControl.requiredRevisionId`, `replies[]` semantics
- [Google Slides API — Add images to a slide](https://developers.google.com/workspace/slides/api/guides/add-image) — 50MB/25MP, PNG/JPEG/GIF, 2KB URL max
- [Google Slides API — Merge data into a presentation](https://developers.google.com/workspace/slides/api/guides/merge) — `replaceAllText`, global-edit pattern
- [Google Slides API — Sample operations](https://developers.google.com/workspace/slides/api/samples/slides) — `getThumbnail` as expensive read (250/min/user)
- [Google Workspace OAuth 2.0 scopes](https://developers.google.com/workspace/slides/api/scopes) — `documents.readonly`, `presentations`, `drive.file`
- [Google OAuth 2.0 — refresh token rules](https://developers.google.com/identity/protocols/oauth2) — 7-day testing expiration, 100 refresh tokens per user
- [PyPI — `google-api-python-client` 2.198.0](https://pypi.org/project/google-api-python-client/), [`google-auth` 2.56.0](https://pypi.org/project/google-auth/), [`google-auth-oauthlib` 1.4.0](https://pypi.org/project/google-auth-oauthlib/) — version verification
- [PyPI — `typer` 0.27.0](https://pypi.org/project/typer/) — "Since version 0.26.0, Typer has vendored Click" (verified in package description)
- [PyPI — `pydantic` 2.13.4](https://pypi.org/project/pydantic/) — version verification
- [PyPI — `uv` 0.11.29](https://pypi.org/project/uv/) — version verification

### Secondary (MEDIUM confidence — community-verified)

- [sourcetodocs.com — Google Slides API practical guide](https://sourcetodocs.com/blog/google-slides-api-practical-guide/) — auth posture, `batchUpdate` as primary endpoint, placeholders vs text frames, master vs layout vs slide inheritance, `replaceAllText` formatting-boundary no-op, font fallbacks, rate limits
- [StackOverflow — Slides createImage max size](https://stackoverflow.com/questions/65424682/what-is-the-max-image-size-when-using-createimage-in-google-slides-api) — 48MP user failure, 25MP ceiling
- [StackOverflow — Get image URL from Google Doc inline object](https://stackoverflow.com/questions/57560633/how-to-get-the-url-to-google-doc-image) — `contentUri` vs `sourceUri` distinction
- [Blurb BookWright](https://www.blurb.com/bookwright) and [Atticus](https://www.atticus.io/) — competitor feature mapping (sampled at 2026-07-18)
- [Slides Generator (workspace marketplace)](https://workspace.google.com/marketplace/app/slides_generator_convert_docsᵀᴹ_to_slide/398255519813) — user complaints about "80% solution needing 20% polish" (confirms lossy-conversion is a known pain point)
- [gdoc-to-gslides on GitHub](https://github.com/ghelleks/gdoc-to-gslides) — large-doc timeouts, 6-min save partial progress, content overflow handling

### Tertiary (LOW confidence / gaps)

- The open-source "Google Docs → Google Slides" tool landscape — local web search returned 0 relevant results; the segment is sparse. Most users use Apps Script one-offs. Not a competitive threat.
- The "image caching" behavior on the Google side (whether changing the image URL forces a refresh or whether Google caches for ~30 min) — community-reported but not documented. If a user reports stale images after re-upload, the workaround is a cache-buster query string.
- Detailed custom-page-size behavior in the Slides API (A4, Letter, 16:9, widescreen are exposed in the UI; custom trim may require `Page Setup > Custom` in the UI rather than the API). Confirm during Phase 4.

---

*Research completed: 2026-07-18*
*Ready for roadmap: yes*
