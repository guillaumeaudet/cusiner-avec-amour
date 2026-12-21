#!/usr/bin/env bash
# Publish the static site to GitHub Pages.
#
# Pushes a FRESH single-commit orphan `gh-pages` branch (force-push).
# Rationale: the site is regenerable build output carrying multi-MB
# enhanced images — an accumulating branch would bloat repo history,
# so each publish is exactly one commit and the old one is discarded.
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

# A stale local gh-pages would block checkout --orphan; drop it.
git update-ref -d refs/heads/gh-pages 2>/dev/null || true

git checkout --orphan gh-pages >/dev/null 2>&1
# Clears index + worktree, INCLUDING .gitignore — which is what makes
# the gitignored site/ files trackable on this branch.
git rm -rf . -q

cp -R "$ROOT/site/." .
git add -A
git commit -q -m "site: publish $(date +%F)"

# ~263MB single-commit push. Raise the HTTP buffer so the request is
# sent buffered rather than chunked — chunked large pushes are prone to
# mid-transfer connection resets and HTTP 408s on flaky links — and
# retry: these failures are transient.
push_ok=0
for attempt in 1 2 3; do
  if git -c http.postBuffer=524288000 push --force origin gh-pages >/dev/null; then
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
