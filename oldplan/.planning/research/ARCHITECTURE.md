# Architecture Research

**Domain:** Document-to-presentation conversion tooling (Google Docs → Google Slides)
**Project:** DocBuilder
**Researched:** 2026-07-18
**Confidence:** HIGH (API surface, quotas, image handling) / MEDIUM (recommended layering — see notes below)

---

## Executive Summary

DocBuilder is a **single-process, locally-run CLI** that ingests many Google Docs, parses them into a recipe-shaped intermediate representation (IR), then renders a single Google Slides deck from that IR. The architecture is a **linear pipeline with one re-entrant edit path**. State lives in two places: a **local on-disk cache** (the IR, image bytes, and a small presentation-manifest JSON) and **Google Drive** (the source Docs, the source images, the generated Slides deck, and a small tool-owned image-hosting folder).

The two APIs we depend on are non-symmetric: the Google Docs API gives a deeply nested, position-indexed JSON tree (paragraphs → runs → text-styles) that is great for reading but expensive to mutate; the Google Slides API gives a flat page-elements model that is excellent at batched `batchUpdate` mutation but has no per-element identity across re-renders. This asymmetry is the single most important architectural fact — it forces a **decoupled, IR-mediated pipeline** rather than a streaming Doc→Slide transform.

The build order therefore follows the data dependency chain: **Auth → Doc ingestion → IR model → Slide render → TOC/cover → Edit engine → State/cache polish**. The first three phases produce a working but unstyled single-recipe renderer; later phases add multi-recipe batching, the master template, the TOC, and finally the global-edit path.

---

## Standard Architecture

### System Overview

```
                                  ┌─────────────────────────────────────┐
                                  │            USER (terminal)          │
                                  └────────────────┬────────────────────┘
                                                   │ CLI args
                                                   ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                           DocBuilder CLI (orchestrator)                  │
│   • parses args, resolves config                                         │
│   • sequences pipeline stages                                            │
│   • reports progress                                                     │
└─────┬──────────────┬──────────────┬──────────────┬──────────────┬────────┘
      │              │              │              │              │
      ▼              ▼              ▼              ▼              ▼
 ┌─────────┐  ┌──────────────┐  ┌─────────┐  ┌──────────────┐  ┌──────────────┐
 │  Auth   │  │  Doc         │  │  Doc    │  │  Layout      │  │  Edit        │
 │  Mgr    │  │  Ingestor    │  │  Parser │  │  Engine      │  │  Engine      │
 │         │  │  (Drive +    │  │         │  │              │  │  (targeted   │
 │ OAuth2  │  │   Docs API)  │  │ Docs    │  │  IR →        │  │   batchUpd)  │
 │ tokens  │  │              │  │  JSON → │  │  SlideOps    │  │              │
 │         │  │  list + get  │  │   IR    │  │              │  │              │
 └────┬────┘  └──────┬───────┘  └────┬────┘  └──────┬───────┘  └──────┬───────┘
      │              │               │              │              │
      │              │               │              ▼              │
      │              │               │      ┌──────────────┐        │
      │              │               │      │  Slide       │        │
      │              │               │      │  Writer      │        │
      │              │               │      │  (Slides API │        │
      │              │               │      │   batchUpd)  │        │
      │              │               │      └──────┬───────┘        │
      │              │               │             │                │
      ▼              ▼               ▼             ▼                ▼
┌──────────────────────────────────────────────────────────────────────┐
│                       State / Cache (local disk)                      │
│  .cache/docbuilder/                                                   │
│   ├── ir/<docId>__<revId>.json          # one IR file per Doc        │
│   ├── images/<sha256>.{png|jpg}         # image cache                 │
│   └── manifests/deck.json               # presentation id + map      │
└──────────────────────────────────────────────────────────────────────┘
      ▲                                                                ▲
      │                                                                │
      │      ┌────────────────────────────────────────────┐            │
      └──────│              Google Workspace APIs         │────────────┘
             │  Drive │ Docs │ Slides                      │
             │   (source Docs, image hosting, output deck)│
             └────────────────────────────────────────────┘
```

### Component Responsibilities

| Component | Owns | Communicates With | Public Surface |
|---|---|---|---|
| **CLI** | arg parsing, config loading, stage sequencing, progress | All other components | entry point only |
| **Auth Manager** | OAuth2 installed-app flow, token persistence (`token.json`), token refresh | Google API clients | `get_credentials(scopes)` |
| **Doc Ingestor** | listing source folder, fetching Document JSON + revision ID, tracking per-Doc changes since last run | Drive API, Docs API | `ingest(folder_id) → [DocRef]`; `fetch(ref) → Document` |
| **Doc Parser** | translating Docs JSON into the project's IR | — (pure function) | `parse(document: Document) → Recipe` |
| **IR (data model)** | typed objects describing a recipe independent of either API | Parser writes it, LayoutEngine reads it, StateStore persists it | `Recipe`, `Section`, `Block` |
| **Layout Engine** | recipe-to-slide-plan: positioning text boxes, images, applying master/layout, computing page numbers, building TOC entry list | reads IR, emits `SlidePlan` | `layout(deck: Deck) → SlidePlan` |
| **Slide Writer** | applying a `SlidePlan` to Slides via `batchUpdate`; uploading images to a tool-owned Drive folder; idempotent re-apply on existing slides | Slides API, Drive API | `write(slide_plan) → PresentationRef` |
| **Edit Engine** | targeted global edits (add footer, swap font, add tag) via small `batchUpdate` calls; IR mutations trigger Slide Writer for affected slides | Slides API, IR, StateStore | `apply(edit: Edit) → Result` |
| **State / Cache** | persistence of IR, images, and a presentation manifest that maps recipe IR → Slides `objectId` | All read/write | filesystem under `.cache/docbuilder/` |

### Recommended Project Structure

```
docbuilder/
├── pyproject.toml                # Python project + tool config
├── README.md
├── .env.example                  # CLIENT_ID, CLIENT_SECRET, FOLDER_ID
├── .cache/                       # local cache (gitignored)
│   └── docbuilder/
│       ├── ir/
│       ├── images/
│       └── manifests/
└── src/docbuilder/
    ├── __init__.py
    ├── cli.py                    # entry point: `docbuilder build`, `docbuilder edit`
    ├── config.py                 # paths, scopes, defaults
    │
    ├── auth/
    │   ├── __init__.py
    │   ├── oauth.py              # OAuth flow + token persistence
    │   └── clients.py            # build Drive/Docs/Slides service objects
    │
    ├── ingest/
    │   ├── __init__.py
    │   ├── drive_listing.py      # list Docs in folder, capture revision IDs
    │   ├── doc_fetcher.py        # fetch Document JSON, cache by (docId,revId)
    │   └── image_downloader.py   # download inline image bytes via contentUri
    │
    ├── ir/
    │   ├── __init__.py
    │   ├── models.py             # Recipe, Section, Block, TextRun, Image, etc.
    │   ├── parser.py             # Document → Recipe
    │   └── serializer.py         # Recipe ↔ JSON (for cache)
    │
    ├── layout/
    │   ├── __init__.py
    │   ├── engine.py             # Recipe[] → SlidePlan
    │   ├── master.py             # master template layout (cover, body, TOC)
    │   ├── cookbook.py           # canonical layouts: title-page, body, image-led
    │   └── toc.py                # generate TOC slide plan from all recipes
    │
    ├── render/
    │   ├── __init__.py
    │   ├── slide_writer.py       # SlidePlan → batchUpdate
    │   ├── image_uploader.py     # local image bytes → Drive folder → URL
    │   ├── batch_builder.py      # build Request dicts (CreateSlide, CreateImage, etc.)
    │   └── idempotency.py        # reconcile existing slide objects before re-render
    │
    ├── edit/
    │   ├── __init__.py
    │   ├── engine.py             # Edit operations
    │   ├── commands.py           # add_footer, swap_font, add_category_tag
    │   └── targets.py            # resolve semantic IDs to Slides objectIds
    │
    ├── state/
    │   ├── __init__.py
    │   ├── cache.py              # .cache/docbuilder/ I/O
    │   └── manifest.py           # PresentationRef + per-recipe objectId map
    │
    └── util/
        ├── __init__.py
        ├── retry.py              # exponential backoff for 429s
        ├── log.py
        └── ids.py                # deterministic, short objectId generation
```

**Structure rationale**

- `ingest/`, `ir/`, `layout/`, `render/`, `edit/` are vertical stages of the pipeline — folder boundaries match the data flow. This makes it easy to swap or stub any one stage.
- `ir/` is pure (no API calls, no I/O); it is the only stage that is exhaustively unit-testable without mocks. Keeping it isolated is the single most important structural property of the codebase.
- `state/` is intentionally separate from `render/` and `edit/`: both depend on it, neither owns it. This is what makes "re-render after one recipe changes" cheap (read IR from cache, don't re-fetch the Doc).
- `auth/` is the only place that touches OAuth. All API clients are built here and passed in.

---

## Data Flow

### Happy Path (initial build)

```
  Drive folder of recipe Docs
            │
            ▼
  ┌──────────────────┐
  │  Doc Ingestor    │  Drive API (files.list)  → [DocRef(docId, name, modifiedTime)]
  │  (drive_listing) │  Docs API  (documents.get) → Document JSON
  └────────┬─────────┘
           │  Document JSON
           ▼
  ┌──────────────────┐
  │  Doc Parser      │  pure function: Document → Recipe
  │  (ir/parser.py)  │  resolves inline objects + lists to typed IR nodes
  └────────┬─────────┘
           │  Recipe (title, sections, blocks)
           ▼
  ┌──────────────────┐
  │  IR Cache        │  write to .cache/docbuilder/ir/<docId>__<revId>.json
  └────────┬─────────┘
           │  Recipe[] for all docs
           ▼
  ┌──────────────────┐
  │  Layout Engine   │  Recipe[] → SlidePlan (cover, body slides, TOC plan)
  └────────┬─────────┘
           │  SlidePlan (a tree of slide → page-element specs)
           ▼
  ┌──────────────────┐
  │  Image Uploader  │  for each unique image hash, upload to tool's Drive folder,
  │  (render/)       │  capture webContentLink URL
  └────────┬─────────┘
           │  SlidePlan + image URLs
           ▼
  ┌──────────────────┐
  │  Slide Writer    │  presentations.create  (first run) → presentationId
  │  (render/)       │  presentations.batchUpdate (every run) → slides built
  └────────┬─────────┘
           │  PresentationRef { presentationId, per-recipe objectId map }
           ▼
  ┌──────────────────┐
  │  Manifest        │  write to .cache/docbuilder/manifests/deck.json
  └──────────────────┘
```

### Re-run Path (only some recipes changed)

The manifest is the key. On every run:

1. Doc Ingestor re-lists the folder and captures `(docId, currentRevisionId)`.
2. For each doc, compare current `revId` against the manifest's stored `revId`.
   - **Unchanged** → reuse the cached IR; do not re-fetch; do not re-render this recipe's slides.
   - **Changed** → fetch the new Document, parse, cache new IR, mark for re-render.
   - **New** → fetch, parse, mark for new-slide creation.
3. Layout Engine builds a `SlidePlan` only for the **delta** (changed + new recipes). The TOC slide is also part of the delta (entries shifted).
4. Slide Writer uses the manifest's `objectId` map to decide:
   - existing recipe + changed content → `updateTextStyle` / `replaceAllText` / `deleteObject` + `createImage` (preserve slide, swap content)
   - new recipe → `createSlide` requests appended after the existing slides
   - removed recipe → `deleteObject` (the user's hand-edits to other slides remain)
5. TOC slide is **always** regenerated (it's cheap, and page numbers shift on any insertion/deletion).

### Edit Path (global edits)

Two distinct edit sub-flows, chosen by the edit's *kind*:

```
  edit command
       │
       ▼
  ┌────────────────┐
  │  Edit Engine   │  classify edit
  └────┬───────┬───┘
       │       │
       │       │  style-only edits (font swap, add footer, change background)
       │       │  → TARGETED BATCH UPDATE (no re-render of recipe content)
       │       │
       │       ▼
       │   ┌───────────────────────────────┐
       │   │  Slides API: batchUpdate      │
       │   │  • replaceAllText on placeholders
       │   │  • updateTextStyle with objectId filters
       │   │  • createImage (footer logo)
       │   │  • updateSlideProperties (background)
       │   └───────────────────────────────┘
       │
       │  content edits (rename section, restructure, swap image)
       ▼
   ┌────────────────┐
   │  IR mutation   │  patch the cached IR JSON
   └────┬───────────┘
        │
        ▼
   Re-route that recipe through Layout Engine + Slide Writer (delta re-render)
```

**Key principle for global edits**: the Slide Writer stamps every element it creates with a **semantic `objectId`** derived from a stable hash of (recipeId, role, index) — e.g. `title_<recipeId>`, `body_block_3_<recipeId>`, `footer_page_num`. The Edit Engine resolves these to live object IDs via the manifest, then issues narrow `batchUpdate` requests. The user's hand-edits in Slides survive because we never `deleteSlide` and recreate when an edit only changes a single element.

---

## Key API Decisions (driven by the underlying Google APIs)

| Decision | Why | Reference |
|---|---|---|
| **Build, don't stream** — use a persisted IR rather than a `Doc → Slide` pipe | Docs API `documents.get` is read-only and rich (paragraphs + runs + text-styles); Slides API `batchUpdate` is mutation-only. Streaming between them loses the IR's biggest benefit: re-render a single recipe cheaply. | [Docs documents.get](https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/get), [Slides batchUpdate](https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations/batchUpdate) |
| **Batches of ≤50 requests** | Slides/Docs write quota is **60 req/min/user**; keep well under it. Most re-render batches will be 5–30 requests. | [Slides limits](https://developers.google.com/workspace/slides/api/limits), [Docs limits](https://developers.google.com/workspace/docs/api/limits) |
| **Exponential backoff on 429** | Both APIs document this; small tool should wrap any client call. | (same) |
| **Exponential backoff on 403/rateLimitExceeded** | Same. Use the standard `2^n + random_ms` algorithm with cap 32s. | (same) |
| **Images go through Drive, not direct upload** | Docs inline images expose a short-lived `contentUri` (≈30 min, requires auth header). The robust path is: (1) download bytes with auth, (2) upload to a tool-owned Drive folder, (3) use the resulting `webContentLink` (or `thumbnailLink` for the right size) as the `CreateImage.url` in `batchUpdate`. | [Docs Document.InlineObject](https://developers.google.com/workspace/docs/api/reference/rest/v1/documents), [Slides CreateImage](https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations/request#CreateImageRequest), [Drive downloads](https://developers.google.com/drive/api/guides/manage-downloads) |
| **`presentations.create` is one-shot** | First run only. Subsequent runs use `batchUpdate` against the existing presentationId stored in the manifest. | [presentations.create](https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations/create) |
| **`WriteControl.requiredRevisionId`** | Use this when the user might be editing the deck in Slides between runs. Prevents silent lost-write conflicts. | [batchUpdate WriteControl](https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations/batchUpdate#WriteControl) |
| **`includeTabsContent=true`** when reading Docs | Multi-tab Docs are now common; the legacy `body` field only exposes the first tab. The `tabs[].documentTab.body` field is the modern, correct path. | [documents.get](https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/get) |
| **`fields=` mask on Docs `get`** | A Document JSON can be huge. Use `?fields=...` to fetch only the structural nodes we parse. | [Drive fields parameter](https://developers.google.com/workspace/drive/api/guides/fields-parameter) (also applies to Docs) |

---

## Intermediate Representation (IR) Design

The IR is the **only** data structure that crosses the API boundary. Its shape is the contract between Parser and Layout Engine. Sketch (Python, but type-annotated for portability):

```python
@dataclass(frozen=True)
class Recipe:
    recipe_id: str               # stable: derived from DocId
    title: str
    source_doc_id: str
    source_revision_id: str
    sections: list[Section]
    cover_image: Image | None    # heuristic: first large inline image

@dataclass(frozen=True)
class Section:
    role: Literal["title", "ingredients", "steps", "notes", "body"]
    heading: str | None
    blocks: list[Block]

@dataclass(frozen=True)
class Block:
    kind: Literal["text", "image", "list", "page_break"]
    text_runs: list[TextRun] | None     # for kind=="text"
    image: Image | None                 # for kind=="image"
    list_items: list[list[TextRun]] | None
    style_hint: StyleHint

@dataclass(frozen=True)
class TextRun:
    text: str
    bold: bool
    italic: bool
    underline: bool
    link: str | None

@dataclass(frozen=True)
class Image:
    local_path: str            # .cache/docbuilder/images/<sha256>.png
    content_type: str
    width_emu: int             # original size, for aspect-ratio preservation
    height_emu: int
    sha256: str                # deduplication key

@dataclass(frozen=True)
class StyleHint:
    paragraph_style: Literal["normal", "heading_1", "heading_2", "title", "subtitle"]
    alignment: Literal["left", "center", "right"]
```

**Design notes**

- `recipe_id` is the **stable identity** of a recipe across re-runs. It is `docId` for direct conversion, or a user-overridable slug. The Slide Writer uses it to compute deterministic `objectId`s so the Edit Engine can find elements later.
- `Section.role` is **best-effort heuristic**, not a hard contract. v1 uses a tiny rule: a heading whose text exactly matches "Ingredients", "Steps", "Method", "Notes" (case-insensitive) gets the role. Everything else is `body`. This is the seam where future "recipe-aware" parsing plugs in.
- `Image.local_path` + `sha256` are the **dedup key**. If 30 recipes use the same logo, it uploads once. The `sha256` is computed on download, so re-runs hit the cache.
- The IR is **flat enough to JSON-serialize** without loss. The cache file is the single source of truth between runs.

---

## Architectural Patterns

### Pattern 1: Idempotent Slide Plan

**What:** every `SlidePlan` is a *declarative* description of what the deck should look like, not a list of deltas. The Slide Writer reconciles it against the live presentation state on every run.

**When:** always for re-runs.

**Trade-off:** slightly more code in the writer (it must fetch the current state, diff, and emit the smallest possible batch), but eliminates an entire class of "I ran it twice and got 800 slides" bugs.

**Example (sketch):**

```python
def reconcile(plan: SlidePlan, live: Presentation, manifest: Manifest) -> list[Request]:
    reqs = []
    live_by_id = {s.recipe_id: s for s in live.slides if s.recipe_id in manifest.map}
    for recipe in plan.recipes:
        if recipe.recipe_id not in live_by_id:
            reqs.extend(create_slide_requests(recipe))
        else:
            existing = live_by_id[recipe.recipe_id]
            reqs.extend(update_slide_requests(existing, recipe))
    for stale_id in live_by_id.keys() - {r.recipe_id for r in plan.recipes}:
        reqs.append({"deleteObject": {"objectId": stale_id}})
    return reqs
```

### Pattern 2: Semantic Object IDs

**What:** every page element the tool creates has an `objectId` whose name encodes its purpose: `title_<recipeId>`, `body_<recipeId>_<idx>`, `footer_pagenum`, `toc_entry_<idx>`. The Edit Engine looks them up by name, not by position.

**When:** every element created by Slide Writer.

**Trade-off:** objectIds are limited to 50 chars and must match `[\w-]{1,50}`. Hash the input if it would exceed, but keep the prefix human-readable for debuggability.

**Example (sketch):**

```python
def make_id(role: str, recipe_id: str, idx: int | None = None) -> str:
    base = f"{role}_{recipe_id}" if idx is None else f"{role}_{recipe_id}_{idx}"
    return base[:50]  # truncate safely; hash if we need stable collisions
```

### Pattern 3: IR as the Single Source of Truth

**What:** the cached IR is the canonical "what was the source Doc" record. The manifest is the canonical "what did we render" record. The live presentation in Drive is the canonical "what does the user see" record. The pipeline always flows IR → live; it never flows live → IR.

**When:** always.

**Trade-off:** if the user hand-edits a recipe in Slides, those edits are not captured back into the IR. This is acceptable for DocBuilder (the user manages content in Docs) and is a feature, not a bug — it keeps the tool from clobbering layout polish the user did manually.

### Pattern 4: Two-Stage Image Pipeline (download → host → reference)

**What:** inline image bytes are pulled from the Docs API (via `inlineObjects[id].inlineObjectProperties.embeddedObject.imageProperties.contentUri` with an auth header), saved to the local cache, uploaded to a tool-owned Drive folder, then referenced from Slides via the uploaded `webContentLink`.

**When:** every image that crosses into a slide.

**Trade-off:** adds a Drive upload step, but it's the only way to make images survive across runs without depending on the 30-minute `contentUri` window. It also enables image deduplication (by sha256).

### Anti-Pattern: Streaming Doc → Slide

**What people do:** call Docs `get` and immediately translate every paragraph into a `CreateShape`/`InsertText` request.

**Why it's wrong:** any pause/error in the middle leaves a half-built deck. Re-runs either duplicate everything or require complex diffing. The IR is cheap; lean on it.

**Do this instead:** persist the IR first, then drive the render from a complete `SlidePlan`. The Doc is read at most once per `(docId, revisionId)`.

### Anti-Pattern: Mutating the IR by Re-parsing the Live Slides

**What people do:** when the user edits the deck in Slides, "reflect" those changes back into the IR.

**Why it's wrong:** Slides has no stable identity for hand-placed elements, and `presentations.get` returns an enormous tree. Detecting "what changed" against intent is intractable.

**Do this instead:** the IR is a one-way projection from Docs. Edits flow Docs → IR → Slides. If the user wants something else in the deck, they edit the Doc and re-run.

---

## State & Caching Layout

All state is on disk under `.cache/docbuilder/` (gitignored). Three subtrees, each with a single owner:

```
.cache/docbuilder/
├── ir/                                        # owner: Doc Parser
│   ├── <docId>__<revId>.json                  # one IR per (doc, revision)
│   └── <docId>__<revId>.json.lock             # transient, for concurrent CLI runs
│
├── images/                                    # owner: Image Downloader
│   └── <sha256>.<ext>                         # deduped by content hash
│
├── manifest/                                  # owner: Slide Writer
│   └── deck.json                              # the canonical projection map
│
└── logs/
    └── run-<timestamp>.log
```

### `manifest/deck.json` shape

```json
{
  "schema_version": 1,
  "presentation_id": "1AbC...xyz",
  "presentation_url": "https://docs.google.com/presentation/d/1AbC...xyz/edit",
  "master_template_id": "1...",
  "last_run": "2026-07-18T14:22:01Z",
  "presentation_revision_id": "abc123",
  "recipes": {
    "<docId>": {
      "recipe_id": "lemon-tart",
      "title": "Lemon Tart",
      "ir_revision": "<revId>",
      "slide_object_id": "p_slide_<docId>",
      "element_object_ids": {
        "title": "title_<docId>",
        "body_0": "body_<docId>_0",
        "image_0": "img_<docId>_0"
      }
    }
  },
  "global_elements": {
    "footer": "footer_global",
    "cover": "cover_global",
    "toc_slide": "slide_toc"
  }
}
```

This file is the **Edit Engine's only input** to resolve a semantic role into a live objectId.

### What lives where (and why)

| Thing | Where | Why |
|---|---|---|
| Raw `Document` JSON | not cached; transient | Cheap to re-fetch, large to store |
| `Recipe` IR | local disk, keyed by `(docId, revId)` | Allows re-render without re-fetching the Doc |
| Inline image bytes | local disk, keyed by sha256 | Survives re-runs; deduped |
| Image hosting URLs | local disk, in manifest | Stable across re-runs unless image changes |
| Presentation | Drive | The user's deliverable; lives where the user is |
| Presentation id + per-recipe objectId map | local manifest | Required to issue targeted edits later |
| Tokens | local `token.json` (chmod 600) | Standard OAuth installed-app flow |

---

## Suggested Build Order

The order below follows the **data dependency chain** — each phase produces a working, testable artifact that the next phase builds on. Phases 1–3 form a minimal "I can render one recipe"; later phases add multi-recipe batching, styling, TOC, edits, and polish.

| # | Phase | Output / Definition-of-Done | Unlocks |
|---|---|---|---|
| **1** | **Auth + Workspace shell** | `docbuilder auth login` opens browser, persists token; can build Drive + Docs + Slides service clients. Has a `docbuilder whoami` command. | Everything else |
| **2** | **Doc Ingestor (read-only)** | `docbuilder list <folder>` prints recipes with `(docId, name, modifiedTime)`. Caches Drive listing locally. | Ingestion start |
| **3** | **Doc Parser + IR** | `docbuilder parse <docId>` fetches a Doc, emits the typed IR, prints it, caches the IR JSON. Unit tests for: title extraction, section detection, image extraction, list flattening, formatting preservation. | Layout input |
| **4** | **Layout Engine + Slide Writer (single recipe)** | `docbuilder render <docId>` produces a 1-slide deck. End-to-end: Drive folder → IR → Slides. Validates the image-upload-to-Drive path. | Multi-recipe |
| **5** | **Multi-recipe batch + Cover + Master** | `docbuilder build <folder>` produces a deck with cover, body slides in folder order, consistent typography. Master template applied. | TOC + edits |
| **6** | **TOC + page numbers** | TOC slide auto-generated with anchor + page-number entries. Regenerated on every build (cheap). | Edits |
| **7** | **Edit Engine** | `docbuilder edit add-footer "My Cookbook 2026"` works without re-rendering recipes. Stable semantic objectIds prove out. Manifest is updated. | Polish |
| **8** | **State hardening + print export** | Idempotent re-runs. `revisionId`-aware reconciliation. `--pdf` flag triggers Drive export to PDF (book format). | Ship |

### Build-order rationale

- **Why auth first (Phase 1):** every other phase needs credentials. Doing this last means re-doing every test.
- **Why read-only ingestor (Phase 2):** validates Drive API access without committing to any output format. Gives a quick "I can see my recipes" win.
- **Why parser+IR before any Slide work (Phase 3):** the IR is the *only* part of the system that is exhaustively testable without mocks. Building it in isolation makes Phase 4 a one-evening integration instead of a week-long mystery.
- **Why single-recipe render before multi-recipe (Phase 4 → 5):** the multi-recipe path is the same as the single-recipe path + a loop. If single-recipe doesn't work, batching won't either. Doing single first isolates bugs.
- **Why cover + master before TOC (Phase 5 → 6):** TOC depends on having slides with page numbers, which depends on the master being applied.
- **Why edits after TOC (Phase 7):** the Edit Engine is the most complex code in the system (semantic IDs, manifest lookup, partial updates). The earlier phases prove the read/write model; Phase 7 proves the edit model.
- **Why print export last (Phase 8):** it is the *only* phase that depends on Slides → PDF export semantics (page size, bleed, color profile), and most of that happens in the Slides UI anyway. A 30-line `files.export` call with `application/pdf` is the core; everything else is docs.

### Phase-by-phase risks that need deeper research flags

| Phase | Likely Research Need | Why |
|---|---|---|
| 3 (IR) | Recipe-section detection heuristics | "Ingredients" vs "Steps" auto-detection is in Out-of-Scope for v1, but Phase 3 still needs a *placeholder* heuristic that the IR model can grow into. |
| 4 (Render) | Drive image hosting details | Tool-owned folder permissions, link-sharing scope, webContentLink vs thumbnailLink trade-offs. |
| 5 (Master) | Slides master/layout JSON schema | If we want to author a master programmatically (vs. "use one we made in the UI"), the layouts/masters API is its own subsystem. |
| 6 (TOC) | Linking + slide anchor IDs | TOC entries need internal links; Slides' `slideLink` relation type is the path. Verify behavior. |
| 7 (Edit) | Text-style range math | `UpdateTextStyle` requires correct `range.startIndex` / `endIndex` against the live shape's text. Errors here silently no-op. |
| 8 (PDF) | Color profile, bleed, trim, page size | Book export is its own topic. `pageSize` on the presentation is the API hook; physical book production is user-level. |

---

## Anti-Patterns (do not do)

| Anti-pattern | Why bad | Do this instead |
|---|---|---|
| Treat the live Slides deck as the source of truth | Slide identity across re-runs is unstable; mutating "what's there" loses user layout work | IR is source of truth; live deck is a derived artifact |
| Stream `documents.get` directly into `batchUpdate` | No way to re-render one recipe; no cache; errors leave partial decks | Parse → cache IR → render from IR |
| Re-upload the same image on every run | Wastes Drive storage and quota | Hash + dedupe; reuse `webContentLink` from manifest |
| Issue one `batchUpdate` per slide | Wastes round-trips; risks partial-deck state on quota | One batch per build, sequenced if it exceeds 50 requests |
| Forget `WriteControl.requiredRevisionId` | User edits in Slides between runs get clobbered | Always pass the last-known revisionId; on 409, refetch and re-plan |
| Use the Docs `contentUri` directly as a Slides image URL | Auth-required, ~30 min TTL | Download → re-host in Drive → reference |
| Hard-code layouts in Slide Writer | Can't swap templates | Layout Engine reads a template descriptor (JSON or Python module) |
| Skip the cover slide for "small books" | Breaks user expectation; the cover is what makes a Slides deck *book-shaped* | Always emit a cover; config controls its content |
| Generate TOC as a static text table | Page numbers shift on every run; static TOC is wrong within one run | TOC is part of every build's SlidePlan |

---

## Integration Points

### External Services

| Service | Integration | Notes |
|---|---|---|
| Google Drive API v3 | `service.files().list()`, `service.files().get_media()`, `service.permissions().create()` | Used for folder listing, image hosting (upload + public link), and final PDF export. |
| Google Docs API v1 | `service.documents().get(documentId=...)` | Read-only for DocBuilder. Always pass `fields=` mask and `includeTabsContent=true`. |
| Google Slides API v1 | `service.presentations().create()` (first run) + `service.presentations().batchUpdate(presentationId=..., body={...})` | The workhorse. Always pass `writeControl.requiredRevisionId` after the first run. |

### OAuth Scopes (minimum required)

- `https://www.googleapis.com/auth/drive.file` — create/edit the tool's own files in Drive (the output deck and the image-hosting folder). **Does not** grant access to the user's existing recipe Docs.
- `https://www.googleapis.com/auth/documents.readonly` — read Docs.
- `https://www.googleapis.com/auth/presentations` — full read/write on Slides (needed for `batchUpdate`).

`drive.file` is intentional: it scopes the OAuth grant to files the tool itself creates, not the user's entire Drive. This is the **principle of least privilege** and should be preserved even if a "share with my whole Drive" flow is added later (which would then be a separate, opt-in flow).

### Internal Boundaries

| Boundary | Communication | Notes |
|---|---|---|
| CLI → stage modules | direct function calls (no message bus) | Single-process tool; no async is needed unless we add a UI later |
| Parser → Layout Engine | typed IR (in-memory) | The IR is the contract |
| Layout Engine → Slide Writer | `SlidePlan` value object | Also in-memory; persisted only in cache after success |
| Slide Writer → Slides API | HTTP via google-api-python-client | Wrapped in retry middleware |
| State/Cache → everyone | filesystem JSON | Each module reads/writes only its own subdirectory under `.cache/docbuilder/` |
| Edit Engine → Slides API | HTTP, narrow `batchUpdate` | Edit Engine reads manifest, does not touch IR unless the edit is content-level |

---

## Quality / Verification Notes

- **API surface confidence: HIGH.** All API claims above are verifiable against the linked Google documentation. Quotas are taken verbatim from the official limits pages.
- **Image pipeline confidence: MEDIUM-HIGH.** The two-stage (download → Drive-host → reference) approach is well-trodden in the Google Workspace developer community. The exact permission sharing scope for the tool-owned folder is the one detail that needs a real-Credentials test in Phase 4.
- **Architecture confidence: MEDIUM.** The components and their boundaries are conventional for this kind of pipeline. The "hybrid edit path" is the most opinionated call — alternatives are "all global edits mutate IR" (loses user hand-edits to *non-edited* slides) and "all global edits are batchUpdate" (can't change content). The hybrid is recommended; if it proves fragile in Phase 7, fall back to IR-mutate for content edits and accept the user-re-edit cost.
- **Build order confidence: HIGH.** The order is the natural dependency chain. Phases 1–4 form a strict vertical slice; everything after is parallelizable in concept.

## Open Questions (to resolve during later phases)

- **Master template authoring:** do we author the master in the Slides UI and just reference its `masterId`, or do we author it programmatically via the layouts/masters API? Recommend: hand-author in UI, store the `masterId` in config. The layouts/masters API is rich but tedious for v1.
- **Image hosting folder location:** a fixed "DocBuilder" folder in the user's Drive, or one folder per generated deck? Recommend: one per deck (under the deck's containing folder), so deleting a deck deletes its images.
- **Print page size:** letter (US) vs A4 vs custom book trim. The Slides `pageSize` is settable; the question is the default and whether the user configures it per build.
- **Concurrent CLI runs:** assume single-user / one CLI process at a time, or add file locking on `manifest/deck.json`? Recommend: assume single-process for v1; the tool is personal, not multi-user.

---

*Architecture research for: DocBuilder (Google Docs → Google Slides recipe-book conversion)*
*Researched: 2026-07-18*
