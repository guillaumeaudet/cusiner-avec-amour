# Phase 1: Foundation - Context

**Gathered:** 2026-07-18
**Status:** Ready for planning

<domain>
## Phase Boundary

User can set up the tool, authenticate to Google, and discover recipe Docs in their Drive. Delivers: OAuth login + token persistence, Typer CLI shell with `auth` and `docs` subcommands, TOML config file, a `whoami` check, and a Drive folder listing that returns Doc name, ID, modifiedTime, and revisionId per recipe. This phase does NOT parse Doc content, render to Slides, or handle images — those are Phases 2 and 3.

</domain>

<decisions>
## Implementation Decisions

### OAuth credentials onboarding
- **D-01:** User pastes `GOOGLE_OAUTH_CLIENT_ID` + `GOOGLE_OAUTH_CLIENT_SECRET` into a `.env` file at the repo root (loaded via `python-dotenv`). README documents the 6-step Google Cloud Console walkthrough (create project → enable Docs+Slides+Drive APIs → configure OAuth consent screen in "External" mode → add the 3 test users → create Desktop OAuth client → copy credentials).
- **D-02:** The `.env` file is gitignored. Ship a `.env.example` template with the variable names and a `# how to get these` comment.
- **D-03:** OAuth consent screen is configured in **External / Testing** mode for v1, with the user's own Google account added as a test user. Production-publish (External / In production) is documented as a one-line README note ("re-publish when you want to share the tool with other users").

### Token storage location
- **D-04:** Refresh token stored at `~/.config/docbuilder/token.json` (XDG Base Directory convention), created with `0600` permissions on first write. Refreshing handled automatically by `google-auth` on subsequent runs.
- **D-05:** Credentials JSON from Google Cloud Console is also stored at `~/.config/docbuilder/client_secret.json` (not the repo) so the Desktop OAuth flow can find it. The `.env` `GOOGLE_OAUTH_CLIENT_ID`/`SECRET` values are convenience references; the tool only needs the `client_secret.json` for the actual flow.

### CLI command structure
- **D-06:** Nested Typer subcommands: `docbuilder auth login`, `docbuilder auth status`, `docbuilder auth logout`, `docbuilder docs list <folder_id>`, `docbuilder docs show <doc_id>`. Auto `--help` documents each. Shell completion is generated for bash/zsh/fish via Typer.
- **D-07:** `docbuilder auth login` opens the user's browser via `InstalledAppFlow.run_local_server(port=0)` and writes the token on success. The first time it runs, it prompts the user to confirm the requested scopes.

### Source Drive selection
- **D-08:** Config file (`docbuilder.toml` at repo root, or `~/.config/docbuilder/config.toml` for global) holds a single `source_folder_id` for v1. Multi-folder support is a v1.x addition noted in CONTEXT deferred.
- **D-09:** `docbuilder docs list` accepts an optional `--folder <id>` flag that overrides the config; useful for one-off exploration. Without a flag, it uses the configured folder.
- **D-10:** The user's actual Drive folder structure (visible locally at `data/Recettes/` with subfolders `Bonus/`, `Desserts/`, `Déjeuners et collations/`, `Entrées/`, `Légumes et condiments/`, `Plats principaux/`, `Recette Ancien Format/`, `Salades/`, `Soupes/`) means the source `Recettes/` folder ID will hold ~9 category subfolders. v1 lists all Docs **recursively** across subfolders and shows the immediate parent folder as a column in the output. Category-based grouping is deferred to Phase 4 (Navigate).

### Rate-limit & error UX
- **D-11:** A `util/retry.py` middleware applies exponential backoff with jitter (`min(2^n + random.uniform(0, 1), 64)s`, cap at 5 attempts) on 429/5xx responses. Every other code path inherits this — no per-call retry logic.
- **D-12:** CLI progress is shown via a Rich progress bar (typer ships with Rich) only when stderr is a TTY AND `--verbose` is set. By default, list operations print a single "Found N docs" summary line and stay quiet. CI / piped usage gets no progress bar.
- **D-13:** Hard failures (4xx other than 429, auth-revoked, etc.) exit with a non-zero status and a `rich`-formatted error block that names the failure, the failing call, and the next step. No stack traces unless `--debug` is set.

### Config file format & schema
- **D-14:** TOML config at `docbuilder.toml` (repo root) for project-scoped settings, with optional `~/.config/docbuilder/config.toml` for global defaults. Project config overrides global. Format chosen over YAML per research (`tomllib` is stdlib, no extra dep, smaller config).
- **D-15:** Required fields: `source_folder_id` (string). Optional fields: `book_title` (string), `output_folder_id` (string), `master_template_id` (string, used in Phase 3). The `output_folder_id` is present but unused in Phase 1 — its absence is logged as an info-level hint, not a warning.

### Token & config on disk security
- **D-16:** Both `~/.config/docbuilder/` and any project-local `docbuilder.toml` containing OAuth client IDs are gitignored by `.gitignore` rules in the README. The shipped `.gitignore` already covers `.env`; the project should document the additional `docbuilder.local.toml` pattern for repo-local overrides.

### the agent's Discretion
- Exact retry / pacing constants (base delay, cap, jitter range) within the bounds in D-11
- Whether `docbuilder docs list` shows a per-Doc preview column (snippet of first 200 chars) — nice-to-have, not required
- Error-message wording (must follow D-13's rich-format requirement)
- The exact Rich progress bar layout (count + ETA, or simple spinner)

### Folded Todos
(No todos folded — none matched Phase 1 scope.)

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project context
- `.planning/PROJECT.md` — Core value, constraints, tech-stack rationale, key decisions log
- `.planning/REQUIREMENTS.md` — All 11 v1 requirements for Phase 1 (AUTH-01..04, OPS-01..03, INGEST-01..03, INGEST-05)
- `.planning/ROADMAP.md` §Phase 1 — Goal, success criteria, and the 3 sub-plans (01-01, 01-02, 01-03)
- `.planning/STATE.md` — Project state, accumulated decisions, blockers (currently includes Phase 3 image-pipeline flags and Phase 5 OAuth-consent-screen-published reminder)

### Stack & architecture
- `.planning/research/STACK.md` — Library versions, OAuth Desktop flow pattern, image pipeline pattern (background only for Phase 1), "what NOT to use" list
- `.planning/research/ARCHITECTURE.md` §Auth + Workspace Shell — Why the OAuth user flow is the only correct choice; token location, scope choices
- `.planning/research/SUMMARY.md` — 1-paragraph research synthesis (high-confidence stack + auth recommendation)

### Pitfalls
- `.planning/research/PITFALLS.md` §1 (API quotas) — Why exponential backoff lives in `util/retry.py` from day one and is inherited by every later call
- `.planning/research/PITFALLS.md` §3 (Auth posture) — Why OAuth user-installed-app with `access_type=offline` + `prompt=consent` is mandatory, and what happens if the consent screen is left in "Testing" mode (7-day refresh-token expiry)

### External (Google-published)
- Google's OAuth 2.0 for Desktop apps quickstart — exact `InstalledAppFlow.run_local_server(port=0)` pattern; the file the tool mirrors is the one in this quickstart
- Google Cloud Console — "Enable APIs and Services" workflow for Docs API + Drive API + Slides API (all three are required at OAuth-consent time even though Phase 1 only uses Docs+Drive)
- Google Docs API reference — `documents.get` (returns Doc with `revisionId` in the body) and `files.list` with `q` query (used by `docbuilder docs list`)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
(None — this is the first phase. No code in the repo yet, only the planning artifacts above. The repo currently contains: `AGENTS.md` (generated GSD project guide), `idea.md` (the original idea), `package.json`/`package-lock.json` (opencode runner config), `README.md` (user-owned, not yet read by GSD), `data/Recettes/` (the user's actual recipe folder structure, gitignored).)

### Established Patterns
- **Stack pattern (locked):** Python 3.11+ with `uv`, `google-api-python-client` 2.198.0, `google-auth-oauthlib` 1.4.0, `typer` 0.27.0, `rich` 15.0.0, `python-dotenv` 1.2.2, `tomllib` (stdlib). No service account, no Node/Go fallback, no custom retry logic outside `util/retry.py`.
- **Auth pattern (locked):** `InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)` → `flow.run_local_server(port=0)` → write refresh token to `~/.config/docbuilder/token.json` → `google.auth.transport.requests.Request()` auto-refreshes on every subsequent call.
- **IR pattern (Phase 2+, not Phase 1):** Pydantic v2 models for every persisted data structure. Phase 1 has no IR — only the Drive Doc list as a list of `(name, docId, modifiedTime, revisionId, parentFolder)` tuples.

### Integration Points
- `docbuilder auth login` → writes `~/.config/docbuilder/token.json` (consumed by every later `gsd_run`-style authenticated call)
- `docbuilder docs list <folder_id>` → calls `drive.files.list` with `q="'<folder_id>' in parents and mimeType='application/vnd.google-apps.document' and trashed=false"` and `fields=files(id,name,modifiedTime,headRevisionId,parents)` — this is the Phase 1 ↔ Drive integration boundary
- `util/retry.py` → used by every call from day one; not optional
- `docbuilder.toml` → consumed by every later phase (Phase 3 reads `output_folder_id` + `master_template_id`, Phase 4 reads the manifest location, etc.)

</code_context>

<specifics>
## Specific Ideas

- The user has 9 category subfolders under their main `Recettes/` Drive folder (`Bonus`, `Desserts`, `Déjeuners et collations`, `Entrées`, `Légumes et condiments`, `Plats principaux`, `Recette Ancien Format`, `Salades`, `Soupes`). The `Recette Ancien Format` folder is likely a legacy dump and may contain differently-formatted Docs — flag for the README so the user knows v1 may produce inconsistent IR for those recipes.
- The user is French-speaking (folder names + the original `idea.md` is grammatically imperfect English suggesting French first language). The CLI help text and README can be English for now (Typer default), but error messages should use the `rich`-formatted style which is locale-agnostic. If a localized CLI is desired later, it's a v1.x addition (all strings are already in one place via Typer's i18n).
- The user explicitly asked for "suggestions to improve the process we will use to edit and layout later" — Phase 1 doesn't deliver edit/layout, but the CLI surface is designed so that the Phase 4 edit commands slot in as additional Typer subcommands without breaking the existing surface.
- The local `data/Recettes/` is a mirror of the user's Drive folder, not a source — the tool reads from Drive via API, never from local disk in Phase 1. `data/` is gitignored.

</specifics>

<deferred>
## Deferred Ideas

- Multi-folder source support (list of `source_folder_ids`) — v1.x addition. v1 single-folder is sufficient.
- OAuth consent screen published-status check + warning when refresh token age > 7 days — Phase 5 verification, not Phase 1. (Pitfall §3 in PITFALLS.md.)
- Token encryption at rest using OS keyring (macOS Keychain, libsecret, Windows Credential Manager) — nice-to-have, plain file with `0600` is sufficient for v1.
- Localized CLI messages (French translation) — v1.x.
- Source-folder watcher mode (auto-rebuild when a Doc changes) — v2 (per REQUIREMENTS.md SRC-03).
- Recipe category assignment heuristic (auto-categorize based on subfolder) — Phase 4 (Navigate), since TOC and section dividers depend on it.
- The `Recette Ancien Format` folder (legacy docs) — defer the "how to handle differently-formatted recipes" question to Phase 2 (Read) when the parser can actually inspect content.

### Reviewed Todos (not folded)
(None — no todos exist yet.)

</deferred>

---

*Phase: 01-Foundation*
*Context gathered: 2026-07-18*
