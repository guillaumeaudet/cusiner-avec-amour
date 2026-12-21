# DocBuilder — sync recipes from Google Drive, build the book.
#
#   make            sync + build                  (the one command)
#   make sync       mirror gdrive:Recettes -> data/Recettes (docx export)
#   make models     fetch Real-ESRGAN binary (+models) for [enhance] images
#   make build      build .pptx + HTML preview into .build/book (offline)
#   make preview    open the HTML preview (no rebuild)
#   make book       open book.pptx
#   make check-images  verify every image in book.pptx is >= MINDPI effective
#   make export-pdf export book.pptx to PDF via PowerPoint itself (AppleScript)
#   make prepress   convert the exported PDF to CMYK GRACoL2013 (print handoff)
#   make print      the whole print pipeline: export-pdf + prepress
#   make prepress-verify check the prepress PDF is print-safe (CMYK + fonts)
#   make prepress-check  verify + open the prepress PDF for a visual check
#   make cropmarks  add printer cut marks (enlarges canvas, sets TrimBox)
#   make site       build the static site (top bar + search) from the
#                   latest HTML export — no rebuild
#   make publish    rebuild the site and push it to GitHub Pages
#   make clean      remove build output
#   make dry-run    preview what the next sync would copy/delete (no changes)
#
# Deletions/overwrites from the mirror are backed up to
# .build/gdrive-removed/<date>/ — never silently destroyed.

UV      := uv
RCLONE  ?= rclone
REMOTE  ?= gdrive:Recettes
DEST    ?= data/Recettes
BACKUP  := .build/gdrive-removed/$(shell date +%Y-%m-%d)
BOOK    := .build/book
HTML    := $(BOOK)/index.html
PPTX    := $(BOOK)/book.pptx
MINDPI  ?= 300
GS      := gs
QPDF    := qpdf
PDFFONTS := pdffonts
POWERPOINT := /Applications/Microsoft PowerPoint.app
ICC     ?= icc/GRACoL2013_CRPC6.icc
PROFILE_ID ?= GRACoL2013_CRPC6
PDF_IN  ?= .build/book/book-exported.pdf
PDF_IN_REPAIRED := .build/book/book-exported-repaired.pdf
PDF_OUT := .build/book/book-gracol.pdf
PDF_MARKS_OUT := .build/book/book-gracol-marks.pdf
MARKS_MARGIN ?= 18
MARKS_OFFSET ?= 6
MARKS_LENGTH ?= 9
MARKS_STROKE ?= 0.25

RCLONE_FLAGS := --drive-shared-with-me \
                --drive-export-formats docx \
                --backup-dir "$(BACKUP)" \
                --exclude "Photo livre de Recettes/" \
                --exclude "Questions ?.docx"

.PHONY: all sync dry-run models build preview book export-pdf check-images prepress prepress-verify prepress-check cropmarks print clean site site-preview publish

## Make it all: sync from Google Drive, then build.
all: sync build

## Mirror the shared Drive folder into data/Recettes.
sync:
	@command -v $(RCLONE) >/dev/null 2>&1 || { echo "rclone not found — run: brew install rclone"; exit 1; }
	@mkdir -p $(BACKUP)
	$(RCLONE) sync "$(REMOTE)" "$(DEST)" $(RCLONE_FLAGS)

## Dry-run: show what the next sync would copy/delete, change nothing.
dry-run:
	@command -v $(RCLONE) >/dev/null 2>&1 || { echo "rclone not found — run: brew install rclone"; exit 1; }
	@mkdir -p $(BACKUP)
	$(RCLONE) sync "$(REMOTE)" "$(DEST)" $(RCLONE_FLAGS) --dry-run -v

## Fetch the Real-ESRGAN binary + models (one-time, explicit download).
models:
	@bash scripts/setup_realesrgan.sh

## Build book.pptx + HTML preview from data/ (no network).
build:
	$(UV) run docbuilder build

## Open the HTML preview.
preview:
	@open "$(HTML)"

## Open the PowerPoint book.
book:
	@open "$(PPTX)"

## Check every picture placed in book.pptx is at least MINDPI effective.
## Fails (exit 1) listing any image that would print below the threshold.
check-images:
	$(UV) run python scripts/check_image_dpi.py $(PPTX) --min-dpi $(MINDPI)

## Export book.pptx to PDF using PowerPoint's own renderer (AppleScript).
## Writes PDF_IN (default .build/book/book-exported.pdf) for make prepress.
## First run: allow the macOS "Terminal wants to control PowerPoint" prompt.
export-pdf:
	@test -d "$(POWERPOINT)" || { echo "PowerPoint not found at $(POWERPOINT) — install Microsoft PowerPoint, or export manually and set PDF_IN=<path>"; exit 1; }
	@test -f "$(PPTX)" || { echo "no book at $(PPTX) — run: make build"; exit 1; }
	@mkdir -p $(BOOK)
	osascript scripts/export_pdf.applescript "$(abspath $(PPTX))" "$(abspath $(PDF_IN))"
	@test -f "$(PDF_IN)" || { echo "PowerPoint ran but wrote nothing at $(PDF_IN) — check the automation permission prompts"; exit 1; }
	@echo "Exported: $(PDF_IN)"

## Convert the exported PDF to CMYK GRACoL2013 (print-shop handoff file).
## Pipeline: qpdf repair pass (PowerPoint writes a broken xref that
## Ghostscript rejects) → Ghostscript converts RGB→CMYK via the GRACoL
## profile (DefaultCMYK device profile) and embeds it as OutputIntent
## (pdfmark prefix file; -sOutputICCProfile does nothing on pdfwrite).
## Both PDF_IN and ICC are overridable: make prepress PDF_IN=... ICC=...
prepress:
	@command -v $(GS) >/dev/null 2>&1 || { echo "ghostscript not found — run: brew install ghostscript"; exit 1; }
	@command -v $(QPDF) >/dev/null 2>&1 || { echo "qpdf not found — run: brew install qpdf"; exit 1; }
	@test -f "$(ICC)" || { echo "ICC profile not found: $(ICC) — download $(PROFILE_ID).icc from Idealliance into icc/ (or set ICC=<path>)"; exit 1; }
	@test -f "$(PDF_IN)" || { echo "no exported PDF at $(PDF_IN) — run: make export-pdf (or set PDF_IN=<path>)"; exit 1; }
	@mkdir -p $(BOOK)
	@sed "s|@ICC_PATH@|$(abspath $(ICC))|" scripts/prepress_outputintent.ps > "$(BOOK)/prepress_outputintent.ps"
	$(QPDF) --warning-exit-0 "$(PDF_IN)" "$(PDF_IN_REPAIRED)"
	$(GS) -dNOPAUSE -dBATCH -sDEVICE=pdfwrite \
	      -sColorConversionStrategy=CMYK \
	      --permit-file-read="$(abspath $(ICC))" \
	      -dEmbedAllFonts=true -dSubsetFonts=true \
	      -dAutoFilterColorImages=false -dColorImageFilter=/FlateEncode \
	      -dAutoFilterGrayImages=false -dGrayImageFilter=/FlateEncode \
	      -o "$(PDF_OUT)" "$(BOOK)/prepress_outputintent.ps" -f "$(PDF_IN_REPAIRED)"
	@rm -f "$(PDF_IN_REPAIRED)"
	$(MAKE) prepress-verify

## Verify the prepress PDF is print-safe. Renderer-independent checks only —
## Ghostscript's own renderer draws these PowerPoint-exported pages blank
## (so inkcov would misreport zeros), poppler/qpdf see the real content:
##   1. OutputIntent with the GRACoL2013 profile embedded
##   2. every image is DeviceCMYK
##   3. no RGB color operators remain in any content stream
##   4. every font is embedded
##   5. page count matches the input (scripts/check_prepress_images.py)
##   6. structure is intact (qpdf --check — catches truncated output)
## Fails (exit 1) with the reason on any violation.
prepress-verify:
	@command -v $(QPDF) >/dev/null 2>&1 || { echo "qpdf not found — run: brew install qpdf"; exit 1; }
	@command -v $(PDFFONTS) >/dev/null 2>&1 || { echo "pdffonts not found — run: brew install poppler"; exit 1; }
	@test -f "$(PDF_OUT)" || { echo "no prepress PDF at $(PDF_OUT) — run: make prepress"; exit 1; }
	@$(UV) run python scripts/check_prepress_images.py "$(PDF_OUT)" --expect-profile "$(PROFILE_ID)" --input "$(PDF_IN)"
	@$(QPDF) --check "$(PDF_OUT)" > /dev/null || { echo "ERROR: $(PDF_OUT) is structurally damaged (qpdf --check failed)"; exit 1; }
	@echo "Structure: qpdf --check clean ✓"
	@$(QPDF) --qdf --object-streams=disable "$(PDF_OUT)" "$(BOOK)/.verify-uncompressed.pdf"
	@rgb_ops=`grep -Eoc '[0-9.]+ [0-9.]+ [0-9.]+ (rg|RG)' "$(BOOK)/.verify-uncompressed.pdf" || true`; \
	rm -f "$(BOOK)/.verify-uncompressed.pdf"; \
	if [ "$$rgb_ops" != "0" ]; then echo "ERROR: $$rgb_ops RGB color operators remain — conversion incomplete"; exit 1; fi
	@echo "Color operators: no RGB left (CMYK/Gray only) ✓"
	@unembedded=`$(PDFFONTS) "$(PDF_OUT)" | awk 'NR>2 && $$(NF-4)=="no"'`; \
	if [ -n "$$unembedded" ]; then \
	  echo "ERROR: unembedded fonts found — the shop would have to substitute them:"; \
	  echo "$$unembedded"; \
	  exit 1; \
	fi
	@echo "Fonts: all embedded ✓"

## Verify + open the prepress PDF for a visual check before sending it to the shop.
prepress-check: prepress-verify
	@open "$(PDF_OUT)"

## Add printer cut marks: canvas grows by MARKS_MARGIN pt per side, the
## original page becomes /TrimBox (what the shop cuts), hairline K-only
## marks drawn outside each trim corner. Produces PDF_MARKS_OUT.
## The unmarked PDF_OUT is kept as-is, so `make print` yields both versions.
cropmarks:
	@test -f "$(PDF_OUT)" || { echo "no prepress PDF at $(PDF_OUT) — run: make prepress"; exit 1; }
	$(UV) run python scripts/add_crop_marks.py "$(PDF_OUT)" "$(PDF_MARKS_OUT)" \
	      --margin-pts $(MARKS_MARGIN) --offset-pts $(MARKS_OFFSET) \
	      --length-pts $(MARKS_LENGTH) --stroke-pts $(MARKS_STROKE)
	$(MAKE) prepress-verify PDF_OUT="$(PDF_MARKS_OUT)" PDF_IN="$(PDF_OUT)"
	@echo "Print file with cut marks: $(PDF_MARKS_OUT)"

## The whole print pipeline: build → PowerPoint export → CMYK GRACoL2013.
## Produces BOTH files: book-gracol.pdf (no marks) and
## book-gracol-marks.pdf (with cut marks) — send whichever the shop wants.
print: build export-pdf prepress cropmarks

## Build the static site from the latest HTML export (no rebuild).
site:
	$(UV) run python scripts/build_site.py

## Rebuild the site and publish it to GitHub Pages (gh-pages branch,
## force-pushed as a fresh single commit). Requires an origin remote.
publish: site
	scripts/publish_site.sh

## Open the static site home page.
site-preview:
	@open "site/index.html"

## Remove build output (.build/book).
clean:
	$(UV) run docbuilder clean
