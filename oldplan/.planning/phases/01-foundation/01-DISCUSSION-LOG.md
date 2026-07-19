# Phase 1: Foundation - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-07-18
**Phase:** 1-Foundation
**Mode:** --auto (all gray areas auto-selected; recommended option chosen for each)
**Areas discussed:** 6 (OAuth credentials onboarding, Token storage location, CLI command structure, Source Drive selection, Rate-limit & error UX, Config file format & schema)

---

## OAuth credentials onboarding

| Option | Description | Selected |
|--------|-------------|----------|
| **.env file with python-dotenv (Recommended)** | User pastes `GOOGLE_OAUTH_CLIENT_ID` + `GOOGLE_OAUTH_CLIENT_SECRET` into `.env` at repo root. README has 6-step Google Cloud Console walkthrough. | ✓ |
| Interactive prompt on first run | Tool asks for credentials in the terminal and writes them to a local config | |
| OS keyring (Keychain/libsecret) | Store client secret in OS keyring; complex first-run UX, not necessary for personal CLI | |

**[auto] OAuth credentials onboarding — Selected: ".env file with python-dotenv" (recommended default).** Standard 12-factor pattern, works in CI, easy to document. Keyring deferred to v1.x as nice-to-have (D-04/D-05 still require `client_secret.json` on disk for the Desktop flow even if the .env is the entry point).

---

## Token storage location

| Option | Description | Selected |
|--------|-------------|----------|
| **`~/.config/docbuilder/token.json` with 0600 (Recommended)** | XDG Base Directory convention, outside the repo, secure permissions | ✓ |
| `~/.docbuilder/token.json` | Hidden directory in HOME, less standard | |
| Inside the repo (e.g. `.docbuilder/token.json`) | Convenient but accidentally committable; not safe | |

**[auto] Token storage location — Selected: "~/.config/docbuilder/token.json with 0600" (recommended default).** Locked in research ARCHITECTURE.md ("token at `0600` outside the repository") and STATE.md ("Token persisted at `~/.config/docbuilder/token.json` with `0600` perms"). Matches XDG, already gitignored by the shipped `.gitignore` (`.opencode/*` covers `data/` and `.docbuilder/` but `~/.config/` is outside the repo entirely).

---

## CLI command structure

| Option | Description | Selected |
|--------|-------------|----------|
| **Nested Typer subcommands (Recommended)** | `docbuilder auth login`, `docbuilder auth status`, `docbuilder docs list <folder_id>` — clean namespaces | ✓ |
| Flat commands | `docbuilder login`, `docbuilder list-docs`, `docbuilder whoami` — fewer keystrokes, less discoverable | |
| Single command with subcommand flags | `docbuilder --login`, `docbuilder --list` — anti-pattern, hard to extend | |

**[auto] CLI command structure — Selected: "Nested Typer subcommands" (recommended default).** Matches research STACK.md ("typer 0.27.0 (vendored Click)") and gives Phase 4 room to add `docbuilder edit add-footer`, `docbuilder edit swap-font`, etc. without breaking the surface.

---

## Source Drive selection

| Option | Description | Selected |
|--------|-------------|----------|
| **Single `source_folder_id` in config (Recommended)** | v1 minimal: one folder ID, recursive listing of Docs across subfolders | ✓ |
| Multiple folder IDs in config (list) | v1.x: source from several folders at once | |
| Per-command folder argument (no config) | v0: `docbuilder list <folder_id>` every time, no persistence | |

**[auto] Source Drive selection — Selected: "Single source_folder_id in config" (recommended default).** Matches the user's actual Drive layout (one `Recettes/` folder containing 9 category subfolders, with Docs inside). v1 lists recursively so category groupings surface as a `parentFolder` column in the output; Phase 4 adds the actual grouping logic for TOC and section dividers.

---

## Rate-limit & error UX

| Option | Description | Selected |
|--------|-------------|----------|
| **Silent backoff + Rich progress on --verbose (Recommended)** | Retry transparently; show progress only when verbose. Quiet in CI/pipes. | ✓ |
| Always-show Rich progress bar | Visible feedback but noisy in scripts and CI | |
| Manual retry with `--retry-failed` flag | User must re-run; bad UX for batch builds | |

**[auto] Rate-limit & error UX — Selected: "Silent backoff + Rich progress on --verbose" (recommended default).** Matches research PITFALLS.md §1 (60 writes/min/user on Docs) and the `util/retry.py` middleware pattern locked in STATE.md. Silent retry keeps the CLI scriptable; `--verbose` is the escape hatch for humans watching the screen.

---

## Config file format & schema

| Option | Description | Selected |
|--------|-------------|----------|
| **TOML at repo root (Recommended)** | `docbuilder.toml` loaded via stdlib `tomllib`; no extra dep | ✓ |
| YAML at repo root | `docbuilder.yaml` via `PyYAML`; more human-friendly for nested config but extra dep | |
| JSON at repo root | `docbuilder.json`; ugly to hand-edit | |

**[auto] Config file format & schema — Selected: "TOML at repo root" (recommended default).** Matches research STACK.md ("TOML (stdlib tomllib)" preferred over YAML). Phase 1 only needs `source_folder_id`; later phases extend the schema (`output_folder_id`, `master_template_id`, `book_title`).

---

## the agent's Discretion

- Exact retry / pacing constants (base delay, cap, jitter range) within the bounds in D-11
- Whether `docbuilder docs list` shows a per-Doc preview column (snippet of first 200 chars) — nice-to-have, not required
- Error-message wording (must follow D-13's rich-format requirement)
- The exact Rich progress bar layout (count + ETA, or simple spinner)

## Deferred Ideas

- Multi-folder source support — v1.x
- OAuth consent screen published-status check + 7-day refresh token warning — Phase 5 verification
- Token encryption at rest using OS keyring — nice-to-have, v1.x
- Localized CLI messages (French) — v1.x
- Source-folder watcher mode — v2
- Recipe category assignment heuristic — Phase 4
- `Recette Ancien Format` legacy folder handling — Phase 2 (when parser can inspect content)
