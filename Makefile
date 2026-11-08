# DocBuilder — sync recipes from Google Drive, build the book.
#
#   make            sync + build                  (the one command)
#   make sync       mirror gdrive:Recettes -> data/Recettes (docx export)
#   make models     fetch Real-ESRGAN binary (+models) for [enhance] images
#   make build      build .pptx + HTML preview into .build/book (offline)
#   make preview    open the HTML preview (no rebuild)
#   make book       open book.pptx
#   make check-images  verify every image in book.pptx is >= MINDPI effective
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

RCLONE_FLAGS := --drive-shared-with-me \
                --drive-export-formats docx \
                --backup-dir "$(BACKUP)" \
                --exclude "Photo livre de Recettes/" \
                --exclude "Questions ?.docx"

.PHONY: all sync dry-run models build preview book check-images clean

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

## Remove build output (.build/book).
clean:
	$(UV) run docbuilder clean
