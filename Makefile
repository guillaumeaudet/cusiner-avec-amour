# DocBuilder — sync recipes from Google Drive, build the book.
#
#   make            sync + build                  (the one command)
#   make sync       mirror gdrive:Recettes -> data/Recettes (docx export)
#   make build      build .pptx + HTML preview into .build/book (offline)
#   make preview    open the HTML preview (no rebuild)
#   make book       open book.pptx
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

RCLONE_FLAGS := --drive-shared-with-me \
                --drive-export-formats docx \
                --backup-dir "$(BACKUP)" \
                --exclude "Photo livre de Recettes/" \
                --exclude "Questions ?.docx"

.PHONY: all sync dry-run build preview book clean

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

## Build book.pptx + HTML preview from data/ (no network).
build:
	$(UV) run docbuilder build

## Open the HTML preview.
preview:
	@open "$(HTML)"

## Open the PowerPoint book.
book:
	@open "$(PPTX)"

## Remove build output (.build/book).
clean:
	$(UV) run docbuilder clean
