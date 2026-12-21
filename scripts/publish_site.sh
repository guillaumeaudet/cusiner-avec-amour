#!/usr/bin/env bash
# Publish the static site to GitHub Pages.
#
# INCREMENTAL commits on `gh-pages`: the new commit sits on the previous
# published one, so each push carries only what changed since last time
# (git cannot reuse the server's objects across the unrelated histories
# of fresh orphan commits — every orphan publish re-uploads the whole
# site). The branch history accumulates only the files that actually
# changed; to flatten it back to one commit, delete the branch on the
# remote once (`git push origin --delete gh-pages`) and publish again —
# the orphan path below runs when origin/gh-pages doesn't exist.
#
# Prerequisites:
#   - origin remote configured (the GitHub repo)
#   - site/ already built (run `make site`, or `make publish` which
#     does both)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! git remote get-url origin >/dev/null 2>&1; then
  echo "ERROR: no 'origin' remote — connect the repo first:" >&2
  echo "  git remote add origin https://github.com/<user>/<repo>.git" >&2
  exit 1
fi

if [ ! -f site/index.html ]; then
  echo "ERROR: no site at site/ — run: make site" >&2
  exit 1
fi

# A build interrupted mid-run can leave site/ inconsistent — a fresh
# site.css on disk while the pages still cache-bust an older one. The
# publish would then ship chrome the pages never reference (and skip
# the page updates entirely). Refuse that state outright.
CSS_HASH="$(python3 -c "import hashlib; print(hashlib.sha256(open('site/site.css','rb').read()).hexdigest()[:10])")"
if ! grep -q "site.css?v=$CSS_HASH" site/index.html; then
  echo "ERROR: site/ is inconsistent — pages don't reference the current" >&2
  echo "site.css hash (interrupted build?). Rebuild first: make site" >&2
  exit 1
fi

# https://github.com/<user>/<repo>.git -> https://<user>.github.io/<repo>/
SLUG="$(git remote get-url origin | sed -E 's#.*github\.com[:/]##; s#\.git$##')"
USER_NAME="${SLUG%%/*}"
REPO_NAME="${SLUG#*/}"
PAGES_URL="https://${USER_NAME}.github.io/${REPO_NAME}/"

# The temp worktree never touches the main checkout.
TMP="$(mktemp -d)"
trap 'git worktree remove --force "$TMP" >/dev/null 2>&1 || true' EXIT

git worktree add --detach "$TMP" >/dev/null
cd "$TMP"

if git rev-parse --verify --quiet origin/gh-pages >/dev/null 2>&1; then
  # Incremental publish: detach onto the published tree and layer the
  # new site on top of it.
  git checkout -q --detach origin/gh-pages
else
  # First publish (no branch yet): a fresh orphan carrying the site.
  # A stale local gh-pages would block checkout --orphan; drop it.
  git update-ref -d refs/heads/gh-pages 2>/dev/null || true
  git checkout --orphan gh-pages >/dev/null 2>&1
  # Clears index + worktree, INCLUDING .gitignore — which is what makes
  # the gitignored site/ files trackable on this branch.
  git rm -rf . -q
fi

# Mirror the site over the worktree: adds, updates AND deletions
# (--exclude=.git keeps the worktree's git pointer file alive).
# --checksum: content, not mtime+size. The worktree checkout happens
# AFTER the build wrote site/ (make publish runs make site first), so
# the freshly checked-out files carry NEWER mtimes than the source —
# and a chrome-only change (the ?v= cache-bust) keeps file sizes
# identical, leaving rsync's quick check nothing to go on. It happily
# skipped every page on a css-only change. Checksumming the whole site
# costs ~2s.
rsync -a --checksum --delete --exclude=.git "$ROOT/site/" ./
git add -A
if git diff --cached --quiet; then
  echo "nothing new to publish: site unchanged since last publish"
  exit 0
fi
git commit -q -m "site: publish $(date +%F)"

# Large pushes can still happen (a batch of re-enhanced images): buffer
# the request rather than streaming it chunked — chunked large pushes
# are prone to mid-transfer connection resets and HTTP 408s on flaky
# links — and retry: these failures are transient.
push_ok=0
for attempt in 1 2 3; do
  if git -c http.postBuffer=524288000 push --force origin HEAD:gh-pages >/dev/null; then
    push_ok=1
    break
  fi
  echo "push attempt $attempt failed, retrying in 10s" >&2
  sleep 10
done
if [ "$push_ok" != 1 ]; then
  echo "ERROR: push failed after 3 attempts" >&2
  exit 1
fi

echo "published: $PAGES_URL"
