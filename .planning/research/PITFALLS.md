# Pitfalls Research

**Domain:** Google Docs → Google Slides recipe-book conversion (Docs ingest, IR transform, Slides assembly, PDF print export)
**Researched:** 2026-07-18
**Confidence:** HIGH (verified against Google official docs, community war stories, and direct read of the Slides/Docs API surface)

---

## Critical Pitfalls

### Pitfall 1: Hard-hitting Google API quota exhaustion (per-user, not just per-project)

**What goes wrong:**
Every batch conversion of N recipe Docs triggers 3N+ API calls (read Doc, read inline objects, list Drive files, write Slides). With Google Docs write quota at **60 write requests/minute per user** and Slides write at **300 writes/minute per project** (lower per-user), a 50-recipe conversion that runs "as fast as possible" hits 429 within seconds, the whole batch halts mid-deck, and you get a half-built Slides file you now have to clean up by hand.

**Why it happens:**
Docs API quotas are *per-user per project*, and you (the script's principal) are a single user. Nobody reads the quota page until 429s show up. Slides API has its own per-user 250/min cap on expensive read calls (e.g. `getThumbnail`).

**How to avoid:**
- Pre-flight a token-bucket rate limiter: 50 writes/min to be safe.
- Implement exponential backoff (Docs docs explicitly recommend `min(2^n + random_ms, 64s)`, jitter up to 1000ms) on every 429.
- For large runs, serialize per-Doc with a small delay (e.g. 250-500ms) between Docs reads so you never reach the write quota.
- Use `batchUpdate` to group slide mutations — atomicity saves a round-trip, not just time.
- Surface a friendly "X of N done, ~Y min remaining" to the user so they don't quit and restart.

**Warning signs:**
- `429 RESOURCE_EXHAUSTED` in logs.
- Logs show the same `read` call retried 6+ times in 30 seconds.
- The first run succeeds for 5 Docs and then mysteriously fails on Doc 6.

**Phase to address:** Phase 1 (auth + ingest) — must build the rate-limiter + backoff before the first batch conversion. Phase 3 (output) needs the same protection for Slides writes.

---

### Pitfall 2: Inline image size limits bite harder than they look (50MB AND 25 megapixels, not OR)

**What goes wrong:**
You extract an inline image from a Google Doc (the typical recipe photo), feed its `contentUri` into Slides API's `CreateImageRequest`, and the API returns `INVALID_ARGUMENT: The provided image is too large` — even though the file is 4MB. The reason: the image is 48 megapixels (a high-res phone photo), which exceeds the **25-megapixel ceiling**. The 50MB file-size cap and the 25MP cap are *both* enforced.

**Why it happens:**
Docs API's `InlineObject.embeddedObject.imageProperties` doesn't surface the actual rendered pixel dimensions cleanly. People assume size-in-bytes is the only constraint.

**How to avoid:**
- After extracting the `contentUri`, download the image locally and:
  1. Verify `pixelWidth * pixelHeight ≤ 25_000_000`.
  2. If over, downscale (PIL/Pillow `thumbnail(max_size)`, `cwebp -resize 2400 2400`, or ImageMagick `convert`) to ~2400px on the long edge.
  3. Re-upload to Drive (or upload to a temporary public URL bucket for the Slides `CreateImageRequest` URL slot).
- Crop to standard recipe aspect ratios (4:3, 3:2) before resizing so the slide template can assume fixed dimensions.
- Slides only accepts **PNG, JPEG, GIF**. WebP, HEIC, AVIF all fail — convert during the downscale step.
- The image URL passed to `CreateImageRequest` is max **2KB** and must be publicly fetchable by Google (not localhost, not expired presigned URLs — signed GCS URLs work if TTL is generous).

**Warning signs:**
- First recipe with a phone photo fails while recipes with web-downloaded images succeed.
- "Image too large" errors on files under 10MB.
- Image insert succeeds but image looks pixelated in the output → means you over-downscaled.

**Phase to address:** Phase 2 (parser/IR) — the image normalization pipeline lives here, before any Slides write.

---

### Pitfall 3: Auth posture is wrong for the use case (service account vs OAuth vs Workspace delegation)

**What goes wrong:**
You pick the most "professional" option (service account) and end up with a deck owned by a non-human account that lives in a Drive the user can never see. Or you pick OAuth-user but forget `prompt=consent` + `access_type=offline` and the refresh token only lasts 7 days because the OAuth consent screen is in **Testing** mode. Or you need to read user Docs but pick a service account without domain-wide delegation.

**Why it happens:**
Google has three orthogonal auth options, each with landmines:
- **OAuth user-installed-app (Desktop)**: requires `access_type=offline` + `prompt=consent` to get a refresh token. Refresh token expires in **7 days** if OAuth consent screen is in "Testing" status; only survives once you Publish the app (still works unverified, no Google review needed for personal use).
- **Service account**: cannot access a personal Google Drive *at all* (no Drive storage). It owns its own Drive that no human can see. Only useful if the docs are in a **Workspace** Shared Drive.
- **Service account with domain-wide delegation (Workspace only)**: impersonates a user via `subject:` in the JWT — only works for **Google Workspace** orgs, not personal Gmail accounts.

**How to avoid:**
- This is a **single-user, personal Gmail** project (PROJECT.md states "Self" + "single-user local CLI"). The correct choice is **OAuth user-installed-app (Desktop) with `access_type=offline` + `prompt=consent`** + a refresh token stored in OS keychain or a local `~/.config/docbuilder/token.json` with 0600 perms.
- Publish the OAuth consent screen (no verification needed for "External" + "In production" if the scope set is non-sensitive; Slides/Docs read+write counts as "restricted" and *does* require a verification flow for public release, but **personal use is grandfathered** as long as you stay under 100 test users or you're not making the app public).
- Use **incremental authorization**: only request the scopes you need at the moment you need them (`documents.readonly` for ingest, `presentations` only when generating output). Avoid `drive` (full access) unless listing a folder requires it.
- **Document this decision** — re-litigating auth in a panic mid-build is a top-3 way to lose a weekend.

**Warning signs:**
- Script silently writes to a service-account Drive you can't open.
- After 7 days, every run fails with `invalid_grant: Token has been expired or revoked`.
- Asking for `https://www.googleapis.com/auth/drive` (full) instead of `drive.file` (per-file) is a Google verification red flag.

**Phase to address:** Phase 1 (setup/auth) — must be decided and validated *before* any other code.

---

### Pitfall 4: Re-running the tool nukes the user's manual slide edits

**What goes wrong:**
You generate the deck on Monday. The user opens it in Slides, fixes the cover, tweaks the TOC, repositions a few images. On Tuesday they add a new recipe and re-run the tool. The tool does the obvious thing: `presentations.batchUpdate` to delete all existing slides, then re-create from scratch. **All of Tuesday's manual edits are gone.**

**Why it happens:**
Default mental model is "regenerate from the IR." But the IR doesn't capture user edits, and the Slides API has no "merge" primitive — every write is destructive against existing state.

**How to avoid:**
- **Persist the IR** (recipes → slides mapping) as a local manifest file (e.g. `.docbuilder/state.json`) keyed by source-Doc ID + last-seen revision ID. On re-run, compare: only the new/changed/deleted Docs trigger slide changes.
- For unchanged recipes, **do nothing** to their slide — leave them alone so the user's manual edits survive.
- For deleted recipes, remove their slide(s).
- For new/changed recipes, create new slide(s) at the end (insertionIndex = current count) so existing positions and their user edits are undisturbed.
- **Regenerate the TOC** at the end of every run (cheap, mechanical), and warn the user if any TOC entries shifted.
- Optional: support a `--force-regenerate` flag for "I broke it, redo from scratch."

**Warning signs:**
- User complains "the tool is destructive" within 3 runs.
- Every run produces a different objectId for every slide (because you're recreating them).
- You find yourself writing "did the user edit anything? well, assume yes" in the code comments.

**Phase to address:** Phase 4 (state / re-runnability) — non-negotiable before the tool is useful day-to-day.

---

### Pitfall 5: TOC page numbers are slide positions, not real page numbers

**What goes wrong:**
The user looks at the printed book and expects "Recipe 23 is on page 47." But the TOC you generated hardcoded "page 23" (the slide's position) into each TOC line. When the user manually reorders slides in Slides (which they will, because print layout is never the same as the read order), the printed "page 23" entry now points to the wrong page. Worse: the slide-number placeholder in Slides is *slide position*, not physical printed page (which depends on paper size and whether a slide spans multiple printed pages).

**Why it happens:**
Google Slides has a `slide_number` placeholder type that you can insert into a layout (Insert → Slide numbers) and it auto-fills with the slide's current position. This is the *slide index*, not the printed page number. The user wants *printed page numbers*, which Slides doesn't compute because it doesn't know how the deck will print.

**How to avoid:**
- For the *book TOC* (a manually-curated list of recipes with their page references), **don't use the `slide_number` placeholder**. Generate the TOC as a regular text table at the end of every run, and on re-run, regenerate it entirely from the current slide order.
- For the *running page numbers in the footer/header*, also use the `slide_number` placeholder but be honest with the user that these are slide numbers, not printed pages, until the final PDF is exported. After export, do a post-pass to stamp real PDF page numbers (using `pypdf`/`qpdf` after the Slides→PDF export) — this is the only way to get true print page numbers.
- The TOC must be **regenerated on every re-run** (Pitfall 4) so it reflects the current slide order.
- A robust TOC slide has: recipe title (linked to its slide via `slideLink`/`relativeSlideLink`), category, and the slide number (placeholder or literal). For a 50-recipe book, this is the single most fragile piece of the entire tool.

**Warning signs:**
- "Why is the TOC wrong when I open it in Slides?" → because the TOC was generated before the user reordered.
- The TOC uses a `slide_number` placeholder for recipe pages but the user wants actual PDF page numbers.
- User adds a recipe to the middle of the book and now every TOC entry after it is wrong.

**Phase to address:** Phase 3 (output) — TOC generation is its own sub-phase. Phase 4 (re-run) — TOC regen on every run.

---

### Pitfall 6: Print export through Slides silently breaks print fidelity

**What goes wrong:**
The final output is "Slides → PDF via File > Download as PDF → print shop." But:
- Google Slides defaults to **16:9 widescreen**, not A4/Letter. The user changes Page Setup to A4 but the slide master has widescreen assumptions baked in (logo positions, margins) and everything is off-center.
- **No bleed support** — Slides has no concept of 3mm bleed, so anything printed edge-to-edge at a print shop gets a white sliver if the trim is off by even 0.5mm.
- **No PDF/X** export. The Slides PDF export is plain PDF; print shops that need PDF/X-1a or PDF/X-4 reject it.
- **Custom fonts** uploaded to the deck may not embed in the PDF. A font that's in Slides' web renderer is not necessarily in the PDF — Slides substitutes a fallback, often visibly.
- **Color profile** is sRGB, not CMYK. Anything that needs to print on a Pantone-coated press will look off (saturation shifts, especially in reds/oranges — common in food photography).
- The `File > Download as PDF` export uses **slide dimensions**, not page dimensions — if a recipe slide has a long ingredients list, it overflows *outside* the printed page, and there's no way to "shrink to fit" per-slide that survives batch export.

**Why it happens:**
Slides was designed for projection, not print. Most documentation treats print as a side feature.

**How to avoid:**
- **Set Page Setup to the actual book trim** (e.g. 6"×9" or 8.5"×11") at the deck level. The custom size applies to all slides — there's no per-slide page size in Slides.
- **Bake a 3mm safety margin** into every template (logo no closer than 8mm from the edge, no background image at the very edge if you ever need bleed).
- For anything going to a real print shop: post-process the Slides PDF with a tool like `pypdf`, `qpdf`, or `ghostscript` to add bleed (extend the page by 3mm and re-mirror the edge), convert to PDF/X-1a (`gs -dPDFX -o output.pdf` with the right ICC profile), and re-embed fonts.
- **Avoid custom fonts in the print template** — stick to Google Fonts standard set (Roboto, Lora, Merriweather, Playfair Display all work) which both Slides and the PDF export will render the same.
- **For the final print PDF, generate it yourself** (e.g. `slides.pdf → print.pdf` with the post-processing pipeline) and document the steps clearly in the tool's README. The user shouldn't be hand-clicking File > Download.
- Test with one recipe first: print on actual paper, check for overflow, check for color, check that nothing is at the absolute edge.

**Warning signs:**
- User asks "how do I print this?" and there's no automated answer.
- PDF export has white borders despite setting custom dimensions.
- Pantone colors look orange when they should look red.
- Custom font renders as Arial in the PDF.

**Phase to address:** Phase 5 (print/export) — last phase for a reason: every earlier phase's output is wrong if this isn't right.

---

### Pitfall 7: The Docs→IR transform is lossy and silently drops information

**What goes wrong:**
You write a parser for Google Docs → IR and you skip over these because they "look rare":

- **Tables** (e.g. nutrition info, ingredient amounts) — `InsertTableRequest` exists but mapping table cells correctly is fiddly; many tools dump the table as a tab-separated text blob and lose all formatting.
- **Nested lists** (lists inside lists) — the `bulletList.nestingLevel` field has limits and the indentation chain is fragile.
- **Footnotes** — almost always lost. If a recipe source has historical notes, they're gone.
- **Comments / suggestions** — `commentUpdates` are a separate response field, easy to miss.
- **Smart chips / @mentions / person references** (`InsertPersonRequest`) — a recipe "by Alice" might render as a chip in Docs that doesn't translate.
- **Equations** (`InsertEquationRequest`) — recipe conversions (1 cup = 240ml) sometimes live in equations. Lost.
- **Headings with mixed formatting** — `replaceAllText` is a no-op if your placeholder spans a formatting boundary (the footgun from the Slides API footgun article: "if someone bolded half of {{client_name}} while editing the template, the API treats it as two separate text runs and the find returns zero occurrences"). The Docs API has a similar issue with `UpdateTextStyleRequest` and `UpdateParagraphStyleRequest` on ranges that include multi-formatting text.
- **Page breaks / section breaks** — `InsertSectionBreakRequest`, `InsertPageBreakRequest`. A recipe might be split across pages in the source Doc and the parser must assemble them.
- **Tab characters, soft line breaks** — the IR usually uses `\n` for paragraphs and `\t` for tabs; misinterpreting these destroys tables and indented lists.
- **Inline images with alt text** — alt text is on `inlineObjectProperties.embeddedObject.title` and `.description`; if you only grab `contentUri`, you lose accessibility.

**Why it happens:**
The IR is built iteratively. The first version handles "title + body + images" and ships. By the time a real recipe comes in with a table of nutritional info and a footnote, the IR has crystallized and the new fields are awkward to add.

**How to avoid:**
- **Start with the IR schema you wish you had at v10**, not v1. Define Recipe = `{title, sourceDocId, sourceRevision, sections: [{type: 'text'|'list'|'table'|'image'|'footnote', content: ...}], images: [{contentUri, sourceUri, altText, width, height, megapixels, ...}]}`. The cost of an unused field is near zero; the cost of a missing field discovered in production is a half-rewrite.
- Use a structured format for the IR (JSON, not a custom DSL) so it's inspectable.
- **Run a "doc round-trip" test suite**: parse 10-20 of your actual recipe docs, dump the IR, eyeball every recipe. The bugs you find here are 10x cheaper than the ones you find in the printed book.
- For things you explicitly **don't** handle, **fail loudly** ("unhandled element: SmartChip at paragraph 14 in doc X") rather than silently dropping.
- For tables: read the entire `table` object (rows, columns, cells, `tableCellStyle`) and produce a structured table in the IR. The slide template can then lay out a `Table` element via `CreateTableRequest`.
- For lists: walk `paragraph.bullet.nestingLevel` recursively. Cap at 3-4 levels in the IR; deeper nesting in a recipe is almost always an error in the source Doc.

**Warning signs:**
- The first time you see a recipe with a table, your parser prints "table not supported" and continues.
- "Why is there an empty space where the footnote should be?"
- Recipe images have no alt text in the output (a11y disaster).
- `replaceAllText` returns `occurrencesChanged: 0` for a heading that obviously exists.

**Phase to address:** Phase 2 (parser/IR) — this *is* the phase.

---

### Pitfall 8: Recipe content is messy and your parser will not survive the first 10 recipes

**What goes wrong:**
Recipe docs written by humans are not consistent. The first 5 might look like:

```
# Apple Pie

Serves 8.

## Ingredients
- 3 cups flour
- 1/2 cup sugar
- 6 apples

## Steps
1. Mix flour and sugar
2. Add apples
3. Bake
```

But then the 6th has:
- "1 1/2 cups" (space inside the fraction) instead of "1½ cups"
- "1/2 tsp. salt" with a period after the unit
- "Three eggs" spelled out
- "2 tbsp melted butter" (adjective placement)
- A header "Directions" instead of "Steps"
- "1 c." instead of "1 cup" (abbreviation)
- Unicode fraction characters: ½ ⅓ ¼ ⅛ — which look great but won't auto-convert to a slash-fraction design
- A photo of the dish above the title (not in the body)
- An embedded YouTube video of the technique
- A sub-recipe: "for the crust, see Basic Pie Crust" with no link
- Two "## Ingredients" sections (one for the crust, one for the filling)
- A nutrition table that the user wants to keep
- A "Notes" section at the end
- An "Equipment" section: "Stand mixer, 9-inch pie pan"
- Cooking times like "1 hr 15 min" that should be "1:15"
- Temperature "350°F" or "350F" or "350° F" or "180°C" or "Gas Mark 4"
- Ingredient amounts in grams (250g flour) instead of cups
- A US/UK mix (US "cup" vs UK "tbsp")
- "1 (15 oz) can tomatoes" — quantity + size in parentheses
- A recipe that references another recipe's image ("see photo on page 12")

**Why it happens:**
PROJECT.md explicitly says "v1 treats the Doc body as a generic rich-text flow" and "Recipe-specific smart parsing is out of scope." That's a correct decision, but it means the IR can't expect structured Ingredients/Steps/Notes sections — it has to handle arbitrary rich text gracefully.

**How to avoid:**
- **The IR is generic** (heading list, paragraph list, image list, table list). Don't try to parse "Ingredients" out of the body. If the user wants Ingredients in the left column and Steps in the right column, that is a **slide-template decision**, not a parser decision.
- **Surface a "structure report"** per recipe: "this recipe has 3 H2 headings (Ingredients, Steps, Notes), 1 table, 4 images." The user reads this and decides if the slide template needs a variant for recipes with notes.
- **For measurements / fractions**, *don't* convert Unicode fractions to slash fractions. The user might prefer Unicode fractions visually. Or vice versa. Make this a config option, not a hard rule.
- **For imperial vs metric**, *don't* auto-convert. Recipe measurements are personal and prescriptive. A user testing their own recipes will be furious if 1 cup became 240ml. Leave the text as-written.
- **For spelling variations** ("tbsp" vs "tbs" vs "T"), leave them as-written. The user is the source of truth on their own recipes.
- For a real "smart parse" (auto-detecting Ingredients vs Steps sections), defer to a later phase and make it **opt-in**, not default.

**Warning signs:**
- "The parser crashed on recipe #6 because it has a 2x2 table."
- "Why are all the Unicode fractions converted to ugly slash fractions?"
- "I lost the 'Notes' section!"
- "Why did the title show up below the photo?"

**Phase to address:** Phase 2 (parser/IR) — design the IR to be generic and section-agnostic. Phase 3 (output) — design the slide template(s) to map IR → slide layout with minimal assumptions about structure.

---

### Pitfall 9: `batchUpdate` atomicity hides partial-failure bugs

**What goes wrong:**
You build a 200-request `batchUpdate` (create slide, insert 50 text runs, insert 5 images, set background, update 8 page properties). Request #137 fails because of an off-by-one in an index. **The entire batch is rejected**, the deck is untouched, the tool reports "error" — but you have no way to know which of the 200 requests was the problem. You stare at the request log for 2 hours.

**Why it happens:**
Google's `batchUpdate` is all-or-nothing ("if any request is not valid then the entire update is unsuccessful and none of the (potentially dependent) changes are applied"). The response includes `replies[]` with the index of each request, but no machine-readable indication of *which* request caused the failure. Some failures return partial success at the `replies` level (each reply maps 1:1 to a request), but the failure is in the outer HTTP layer, not the per-request replies.

**How to avoid:**
- **Build requests in named groups**: `const createSlideReqs = [...]`, `const insertTextReqs = [...]`, `const insertImageReqs = [...]`. Each group is its own `batchUpdate` call. A failure in `insertImageReqs` doesn't roll back `createSlideReqs`.
- Within a group, keep the batch small (≤50 requests). If a single slide needs more, split across multiple batches.
- **For debugging**, add a `--dry-run` mode that dumps the request JSON to a file without sending it. Diff it against a known-good run.
- Capture the full `replies[]` array (it always has the same length as `requests[]`) and log which indices have non-empty replies vs. empty replies.
- Catch `HttpError` with `e.code`, `e.message`, `e.errors[].reason`. Common reasons: `INVALID_ARGUMENT`, `FAILED_PRECONDITION`, `PERMISSION_DENIED`, `NOT_FOUND`, `RESOURCE_EXHAUSTED` (quota).

**Warning signs:**
- A single recipe conversion that involves 20+ requests per slide produces 1 huge `batchUpdate`.
- "The deck is in a half-state" — some slides exist, some don't, no obvious error.
- Logs say "batchUpdate failed" with no context about which request.

**Phase to address:** Phase 3 (output) — design the request-builder from day 1 around named groups + dry-run.

---

### Pitfall 10: Hidden pitfalls in the Slides element model (placeholders vs text frames, master vs layout vs slide)

**What goes wrong:**
A recipe in the source Doc has the title styled as a *Heading 1* paragraph. You map H1 → "title" in the slide template. The slide ends up with the title *inside a regular text box* (not a `TITLE` placeholder), so when the user changes the master or layout's title font, the title doesn't update. Worse: when the user adds a `<page number>` field to the layout's title-area, your title text isn't in the right zone. The whole "I changed the master and it updated 40 slides" promise of Slides breaks.

Other sub-pitfalls in the same family:
- **Replace text across formatting boundaries** is a silent no-op (the `occurrencesChanged: 0` footgun from the API article).
- **Master vs layout vs slide inheritance** — the brand logo on the master is invisible to your code that targets "the slide" with `replaceAllShapesWith`. The shape lives on the master, the replacement fails, you get a "missing logo" bug that's actually a "wrong target" bug.
- **Custom fonts on PDF** — deck looks correct in slides.google.com, exports as Arial in the PDF.

**Why it happens:**
The Slides element model is three-level (master → layout → slide) with `placeholder` types. Most generated decks treat Slides like a flat canvas, which works until the user wants to update the template.

**How to avoid:**
- When you create slides, **use real placeholders** (`CreateSlideRequest.slideLayoutReference.predefinedLayout = 'TITLE_AND_BODY'` etc.) and write to the placeholder's `objectId`. Don't create free-floating text boxes for things that have a semantic role (title, body, page number).
- For the page-number field, use the `slide_number` placeholder on the master/layout, not a free text box with a hardcoded number.
- Document the master/layout hierarchy in the tool's README so the user knows what to edit at what level.
- For recipe-specific content (title, image, body text), target a placeholder where possible; only fall back to free-floating elements when the template genuinely needs that.
- Pre-validate custom fonts: open the deck in the Slides web UI and export to PDF; if any text falls back to a different font, switch the font in the template to a Google standard one.

**Warning signs:**
- "I changed the title font on the master and only the new slides updated."
- `replaceAllText` returns 0 for a string you can see in the UI.
- PDF export shows Arial where the template shows Playfair Display.

**Phase to address:** Phase 3 (output) — design the slide templates using real placeholders from day 1.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Skip the IR, stream Doc→Slides directly | One phase instead of two | No re-runnability, no global edits, no debuggability, no audit trail | Never — even for MVP the IR is non-negotiable |
| Re-create the whole deck on every run (no state diff) | Simpler code | User loses all manual edits after run 2 | Never for a tool the user runs more than once |
| Use a service account for personal Drive | No OAuth dance | Files are invisible to the user; auth never works right | Never |
| Use Slides' default 16:9 and call it "print-ready" | Saves Page Setup config | Print shop rejects the file or output is 5% of the page | Never for an actual book |
| Hardcode a single Google font (e.g. Roboto) | Simpler template | User can't customize typography | Acceptable for v1 if documented as a limitation |
| Store refresh token in plaintext `~/.config/docbuilder/token.json` | Easy | Token leak = full Drive access | Acceptable for a personal CLI *if* perms are 0600; never for multi-user |
| Ignore tables, footnotes, and smart chips in the parser | Faster v1 | First recipe with a table breaks the parser | Acceptable for v1 if you *explicitly* fail-loud, not silently |
| Use the `slide_number` placeholder as the TOC entry reference | Slides updates the number automatically | Number is *slide position*, not *printed page number* | Acceptable if the user knows and the TOC is regenerated on re-order |
| Skip rate limiting on the first prototype | Faster debugging | First 20-Doc batch hits 429 within 30 seconds | Acceptable for prototype with 1-2 Docs; mandatory for batch |

---

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Google Docs API (`documents.get`) | Not requesting `inlineObjects` field | Pass `?fields=*` or explicit `inlineObjects,lists,tables,documentStyle` in the request |
| Google Docs API (`documents.get`) | Treating `inlineObject.contentUri` as the public image URL | `contentUri` is a *rendered* version; `sourceUri` is the original. For high-res use, extract the Drive file ID and download the original via `Files.get(alt=media)` |
| Google Docs API | Ignoring `revisionId` on the document | Use `WriteControl.requiredRevisionId` in `batchUpdate` to prevent lost writes; `revisionId` is only valid for 24h |
| Google Drive API | Calling `files.export` to download a binary image | Use `files.get(fileId, alt='media')` for binary content; `export` is for native Drive files (Docs/Sheets/Slides) |
| Google Slides API (`CreateImageRequest`) | Passing a `localhost` or expired presigned URL | URL must be publicly fetchable by Google; signed GCS URLs work if TTL is generous (≥2 min) |
| Google Slides API (`CreateImageRequest`) | Assuming PNG/JPEG/GIF only is a hard limit | It is — WebP, HEIC, AVIF must be converted before insertion |
| Google Slides API (`CreateImageRequest`) | Exceeding 25 megapixels on a "small" file | Pixel-count limit is separate from file-size limit; both enforced |
| Google Slides API (`presentations.create`) | Not setting `pageSize` to book dimensions | Slide dimensions are set at the presentation level; you can set them via `PageProperties` but only A4/Letter/16:9/widescreen are exposed in UI; for custom, use `Page Setup > Custom` *after* the deck is created (no API for fully custom dimensions; you may need to set via Slides UI then mutate) |
| Google Slides API (`replaceAllText`) | Expecting a hit on a placeholder that spans a formatting boundary | No-op. Ensure placeholders are within a single formatting run. Lint the template |
| Google Slides API (`replaceAllShapesWith`) | Pointing at a shape on the master | Only matches shapes on the slide (not master/layout). The original brand logo is on the master and stays untouched |
| Google Slides API (`duplicateObject`) | Trying to fill a duplicated slide in the same `batchUpdate` | The new objectId isn't known until the response. Duplicate first, then fill in a second batch |
| Google Slides API | Assuming `slide_number` placeholder prints the printed page number | It's the slide's position index, not the printed page. For true printed page numbers, post-process the exported PDF |
| Google OAuth | Setting `access_type=online` and expecting a refresh token | `access_type=offline` is required for a refresh token; the *first* consent must also include `prompt=consent` |
| Google OAuth | Leaving the consent screen in "Testing" mode | Refresh tokens expire in 7 days in Testing mode. Publish the app (no verification needed for personal use) |
| Google Slides PDF export | Exporting from `File > Download` programmatically | There's no API for the direct PDF download; use `Drive.Files.export(fileId, 'application/pdf')` after the deck is created |

---

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| One `batchUpdate` per slide | "Why is the deck taking 5 minutes for 20 recipes?" | Group by recipe OR by request-type; send ≤50 requests per batch | >10 recipes |
| Re-downloading every image from Drive on every run | Each Doc parse takes 30s for a 5-image recipe | Cache by `sourceUri` + `revisionId`; invalidate on `revisionId` change | >20 recipes |
| Re-parsing every Doc on every run | Re-runs take 5 min for a 50-recipe book | Cache the IR keyed by `sourceDocId + revisionId` | >10 recipes, re-runs |
| `getThumbnail` for every slide to verify layout | Hits Slides "expensive read" quota (250/min/user) | Only call during interactive debugging; never in the batch path | >50 slides per run |
| Searching the whole Drive for recipe docs on every run | `files.list` returns everything; pages pile up | Filter by `name contains 'recipe'` OR by a specific folder ID; use `q` parameter | >1000 files in Drive |
| Synchronous `presentations.get` to verify after every `batchUpdate` | Doubles the API call count | Only `get` when you need a new revision ID or to verify the final state | Always — get is expensive |

---

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Committing `client_secret.json` or service account key to git | Full Drive access for anyone with the repo | `.gitignore` from day 1; secret manager for production |
| Storing refresh token in plaintext in a project directory | Same as above for the token | OS keychain (macOS Keychain, Linux Secret Service) or `~/.config/docbuilder/` with 0600 perms |
| Requesting `https://www.googleapis.com/auth/drive` (full Drive) | Verification red flag, bigger blast radius | Use `drive.file` (per-file) or `drive.readonly` for ingest |
| Putting `prompt=none` for silent re-auth | User can be silently re-authed as the wrong account if cookie tampered | Always use `prompt=consent` for first auth, `prompt=none` only for incremental auth with verified session |
| Skipping `state` parameter in OAuth | CSRF: an attacker can complete a flow with *their* credentials and bind to *your* session | Use a random `state` token, verify on callback |
| Downloading images from arbitrary Drive sources without size/dimension checks | Memory exhaustion (gigapixel photos) | Pre-validate; reject or downscale anything >25MP or >50MB before processing |
| Logging the full `requests[]` payload including image URLs | Signed URLs leak into logs | Log request *count* and *types*, not the full payload |

---

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| "All your recipes have been processed!" then 5 minutes of silence while it actually runs | User kills the process, restarts, double-runs | Stream progress: "Parsing doc 12/50: Apple Pie... ✓" with a per-recipe line |
| Re-run silently drops the user's slide edits | User loses 30 min of manual layout work | Diff against state.json, only touch changed recipes, regenerate TOC, warn the user what changed |
| Tool generates a deck and the user has to click "File > Download as PDF" themselves | Off-script; the tool is supposed to handle this | Tool calls `Drive.Files.export('application/pdf')` and writes to local disk; print post-processing pipeline is a separate step the user invokes explicitly |
| Tool errors with `INVALID_ARGUMENT` and no context | User can't fix the source Doc | Map known errors to actionable guidance: "Recipe 'Apple Pie' has an image that's 48MP. Reduce photo size or re-export at 2400px wide." |
| Tool produces 50 slides, user has to manually rearrange them in print order | The whole point of the tool is automation | Provide a `--order` flag that takes a CSV/JSON of recipe order; default to source-Doc alphabetical |
| Tool produces a deck with the wrong page size and the user doesn't notice until they print 200 pages | Money + time wasted | Validate page size in the README and in the first-run wizard; refuse to generate if it's not book-shaped |
| "Refresh token expired" with no actionable next step | User has to Google the error | Detect 7-day testing expiration and emit a one-liner: "Your OAuth app is in Testing mode. Run `docbuilder auth --publish` to make tokens persistent." |
| Image inserts silently get cached by Google and don't update on re-run even when the user re-uploaded | User confused why "new photo" still shows old photo | This is a Google-side caching issue; surface it: "Images are cached by Google for ~30 min. To force-refresh, change the image URL with a cache buster." |
| Tool assumes US Letter; user wants A4 | Whole deck needs re-generation | Make page size a first-class config option; document tradeoffs |

---

## "Looks Done But Isn't" Checklist

- [ ] **Image insertion:** Often missing the 25-megapixel ceiling (not just 50MB) — verify by inserting a 4000×6000 photo
- [ ] **Image insertion:** Often missing non-PNG/JPEG/GIF (WebP, HEIC) conversion — verify with a phone photo
- [ ] **Image insertion:** Often missing alt-text propagation from the source Doc — verify by inspecting the slide's accessibility tree
- [ ] **Auth:** Often missing `access_type=offline` — verify by killing the process mid-run and re-running 7 days later
- [ ] **Auth:** Often missing `prompt=consent` on first auth — verify by clearing cookies and re-auth flow
- [ ] **Auth:** Often using a service account for personal Drive — verify the deck appears in the user's Drive, not a phantom one
- [ ] **Rate limiting:** Often missing exponential backoff — verify by running against 100 Docs and checking for 429s
- [ ] **Rate limiting:** Often missing per-user vs per-project quota distinction — verify the error message includes the quota name
- [ ] **TOC:** Often hardcoding slide numbers into TOC text — verify by reordering slides in Slides and seeing if the TOC still matches
- [ ] **TOC:** Often not regenerating on re-run — verify by adding a new recipe and checking the TOC
- [ ] **Re-runnability:** Often overwriting all slides on re-run — verify by manually editing one slide and re-running
- [ ] **Re-runnability:** Often not detecting deleted source Docs — verify by deleting a source Doc and re-running (should remove its slide, not leave a broken reference)
- [ ] **Print export:** Often missing page size config — verify by checking File > Page Setup in the generated deck
- [ ] **Print export:** Often missing custom font fallback check — verify by PDF-exporting and inspecting the PDF font list
- [ ] **Print export:** Often missing bleed/safety margin — verify by printing one page on actual paper and checking edges
- [ ] **Parser:** Often dropping tables — verify with a recipe that has a nutrition table
- [ ] **Parser:** Often dropping footnotes — verify with a recipe that has a historical note
- [ ] **Parser:** Often misinterpreting tabs and soft line breaks — verify with a recipe that has a "method" table
- [ ] **Parser:** Often losing image alt text — verify by reading the IR JSON
- [ ] **IR:** Often not persisting the IR to disk — verify by inspecting `.docbuilder/` after a run
- [ ] **State management:** Often not handling the "source Doc was deleted" case — verify by deleting a source Doc between runs
- [ ] **State management:** Often not handling the "source Doc revision changed" case — verify by editing a recipe and re-running
- [ ] **Slide template:** Often using free-floating text boxes instead of placeholders — verify by editing the master font and seeing if recipe titles update
- [ ] **Recipe content:** Often auto-converting "1/2 cup" to "½ cup" (or vice versa) without user consent — verify by checking output
- [ ] **Recipe content:** Often auto-converting units (cups → grams) — verify by checking output

---

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Half-built deck from a failed batch | LOW | `Drive.Files.delete(deckId)` and re-run; build is idempotent if state.json is intact |
| OAuth refresh token expired (7-day testing) | LOW | Re-run `docbuilder auth`; consider publishing the OAuth consent screen for persistence |
| Service account wrote to a Drive you can't see | MEDIUM | Find the service account's email (in the service account JSON), grant your user access via the Google Admin console, or re-do the auth as OAuth user |
| Used `replaceAllText` on a placeholder that spans a formatting boundary (silent no-op) | LOW | Reformat the source Doc's placeholder region to be a single formatting run, or use `insertText` instead |
| Image insert failed for 25MP file | LOW | Add the downscale step, re-run; cached images may need cache-buster URLs |
| Used default 16:9 and printed 200 pages on A4 with content cut off | MEDIUM | Re-set Page Setup to book dimensions, re-check all template content positions, regenerate |
| Re-run wiped user's manual edits | HIGH | If user has Drive revision history, restore from there; otherwise the edits are gone — this is the #1 reason to ship Pitfall 4 (state diff) before any user adopts the tool |
| Deck PDF used Arial instead of custom font | MEDIUM | Switch the template font to a Google standard font and regenerate; check both the Slides web view and the PDF export |
| TOC entries point to wrong pages because the user reordered in Slides | LOW | The TOC is regenerated on every run; just re-run after the user is done reordering |

---

## Pitfall-to-Phase Mapping

How the suggested roadmap phases should address these pitfalls.

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| #1 Quota exhaustion | Phase 1 (auth + ingest) | Run a 20-Doc conversion end-to-end, observe backoff behavior, no 429s |
| #2 Image size limits | Phase 2 (parser) | Try 5 recipes with phone photos, including one >25MP, verify all slides have images |
| #3 Auth posture | Phase 1 (auth + setup) | Generate one deck, verify it appears in the user's Drive; wait 8 days, verify refresh token still works |
| #4 Re-run nukes edits | Phase 4 (state / re-runnability) | Edit a slide, re-run, verify the edit survives; add a new recipe, verify only its slide is added |
| #5 TOC page numbers | Phase 3 (output) | Reorder slides in Slides, re-run, verify TOC entries are correct |
| #6 Print export | Phase 5 (print/export) | Export to PDF, print one page on actual paper, check edges and color |
| #7 Lossy Docs→IR | Phase 2 (parser) | Parse 10 real recipe docs, eyeball every IR, document what was dropped |
| #8 Recipe content | Phase 2 (parser) + Phase 3 (output template) | Run on 10 real recipes with intentionally varied structures, verify IR and slides handle each |
| #9 batchUpdate atomicity | Phase 3 (output) | Introduce a deliberate error in the 137th request of a 200-request batch, verify a clean error message and partial state |
| #10 Placeholders vs text frames | Phase 3 (output) | Edit the master font, verify all recipe titles update; export to PDF, verify fonts are not substituted |

---

## Sources

- Google Docs API usage limits: https://developers.google.com/workspace/docs/api/limits (per-user write quota 60/min, read 3000/min, exponential backoff pattern) — HIGH
- Google Docs API batch: https://developers.google.com/workspace/docs/api/how-tos/batch (batchUpdate atomicity, validation-before-application) — HIGH
- Google Docs API batchUpdate: https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/batchUpdate (request/response shape, WriteControl) — HIGH
- Google Slides API add image: https://developers.google.com/workspace/slides/api/guides/add-image (50MB / 25MP / PNG-JPEG-GIF / 2KB URL max) — HIGH
- Google Slides API slide operations: https://developers.google.com/workspace/slides/api/samples/slides (create, duplicate, move slides; getThumbnail as expensive read) — HIGH
- Google Slides API pages: https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations.pages (PageElement model, placeholders, slide_number placeholder) — HIGH
- Google Slides API getThumbnail: https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations.pages/getThumbnail (30-min URL lifetime, expensive-read quota cost) — HIGH
- Google OAuth 2.0: https://developers.google.com/identity/protocols/oauth2 (refresh token expiration rules, 7-day testing mode, 100 refresh tokens per user) — HIGH
- Google OAuth best practices: https://developers.google.com/identity/protocols/oauth2/resources/best-practices (incremental authorization, state param, DPoP) — HIGH
- StackOverflow: Get image URL from Google Doc inline object: https://stackoverflow.com/questions/57560633/how-to-get-the-url-to-google-doc-image (contentUri vs sourceUri distinction, kix.* ID format) — MEDIUM (community-verified)
- StackOverflow: Slides createImage max size: https://stackoverflow.com/questions/65424682/what-is-the-max-image-size-when-using-createimage-in-google-slides-api (48MP user failure, 25MP ceiling) — MEDIUM
- Source to Docs practical guide to Slides API: https://sourcetodocs.com/blog/google-slides-api-practical-guide/ (auth posture, batchUpdate as primary endpoint, placeholders vs text frames, master vs layout vs slide, replaceAllText formatting-boundary no-op, font fallbacks, rate limits) — HIGH (current, detailed, code-validated)
- Now a Techie custom dimensions: https://nowatechie.com/2024/12/23/how-to-set-custom-dimensions-in-google-slides-for-printing/ (Slides page setup is all-or-nothing per deck, custom size for printing) — LOW
- Ewan Printing bleed/margins: https://ewanprinting.com/2025/07/04/bleed-and-margins/ (3mm standard bleed, PDF/X for print shops) — MEDIUM
- Slides Generator (competitor) reviews: https://workspace.google.com/marketplace/app/slides_generator_convert_docsᵀᴹ_to_slide/398255519813 (real user complaints about "very limited functionality, misleading and poor results" — confirms lossy-conversion is a known pain point) — MEDIUM
- gdoc-to-gslides (competitor) GitHub: https://github.com/ghelleks/gdoc-to-gslides (large doc timeouts, 6-min save partial progress, content overflow handled by shrinking font) — MEDIUM
- Google Docs to Slides community guides (slidesai.io, thebricks.com) — confirmed widespread pain with formatting loss, manual cleanup, and "80% solution needing 20% polish" — MEDIUM

---

*Pitfalls research for: DocBuilder (Google Docs → Google Slides recipe book)*
*Researched: 2026-07-18*
