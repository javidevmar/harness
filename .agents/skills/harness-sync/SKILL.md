---
name: harness-sync
description: "Interactive, change-aware guide for syncing and reconciling an existing SDD harness installation using the machine-level harness CLI. Use whenever updating, upgrading, refreshing, or syncing the harness in a target repo, changing configured runners, migrating harness versions, or resolving harness sync warnings and obsolete files — even if the user only says 'actualiza el arnés', 'sync the harness', 'refresh skills', 'add/remove a runner', or 'reconcile harness changes'."
---

# Harness Sync (Change-Aware, Zero-Assumption Reconciliation)

This skill ships inside every target repository so an agent can safely update
inherited harness assets and guide the user through every resulting change,
warning, and project-file reconciliation without ever guessing.

## Core Rule: Never Assume — Always Ask with Native Questions

Syncing a harness can overwrite locally edited inherited files, delete obsolete
skills, change validator schemas, or require manual updates in project-owned
files (`AGENTS.md`, `harness.config.json`, `opencode.json`). Acting on
assumptions risks losing project customizations, mixing harness upgrades with
in-progress feature work, or breaking active `test-lock` manifests.

Therefore:
- **Never assume** the branch strategy, whether to overwrite local edits,
  whether to delete kept obsolete files, how to reconcile project-owned files,
  or whether to commit/push.
- **Always use the host's native structured question tool** (for example
  `ask_question` in Antigravity / T3 Code, or the active runtime's native
  multi-choice / user-input tool) at every decision point. Present detected
  facts and put the recommended option first. Fall back to plain numbered
  questions only when the runtime exposes no native question tool.
- **Inspect read-only first**, explain what will happen, and get explicit user
  confirmation before running `harness sync`, editing any file, or running any
  `harness git ... --approved` command.

## Phase 0 — Read-Only Pre-Flight Inspection

Do not modify any file or git state during pre-flight.

1. **Verify machine-level CLI**:
   - Run `which harness` and `harness --version`.
   - Never look for a vendored `.harness/bin/harness` (the CLI is machine-level
     only). If `harness` is missing from `PATH`, stop and ask the user how to
     proceed.
2. **Detect mode, version, and configuration**:
   - Check whether `.harness` is a symlink (`link` mode) or directory with
     `.harness/VENDOR` (`vendor` mode).
   - Read `harness.config.json`: `harness_version`, `runners`, `checks`,
     `agents`.
   - In `vendor` mode, read `.harness/VENDOR`: previous `harness_version`,
     `updated`, `runners`, and `shared` SHA-256 map.
3. **Inspect git & SDD queue state (read-only)**:
   - Check current branch, default/base branch (`development` preferred over
     `main`/`master`), and `git status --porcelain`.
   - Read `feature_list.json` and check `progress/` for any `in_progress`
     feature or active `progress/tests_<name>.lock.json`.
   - Run `harness doctor .` (without modifying files) to capture the pre-sync
     baseline — especially any locally modified inherited files that `sync`
     would overwrite!

## Phase 1 — Pre-Sync Decisions (Native Questions)

Present the pre-flight findings briefly, then ask every applicable question via
the native question tool before touching anything:

### 1. Active feature / dirty tree guard (if applicable)
If there is an `in_progress` feature, an active `test-lock`, or uncommitted
changes:
- Surface the exact feature(s) or dirty files.
- Ask the user whether to pause and finish/clean current work first
  (recommended), inspect the dirty files, or continue anyway.

### 2. Branch strategy (mandatory check in `vendor` mode; check in `link` mode if tracked files will change)
In `vendor` mode, the standard workflow is:
**update default branch -> create dedicated `chore/<name>` branch -> sync ->
reconcile -> `./init.sh --strict` -> PR & mandatory merge into default branch**.
- If on a protected branch (`main`, `master`, `development`, or
  `git.protected_branches`): ask whether to create a dedicated branch off the
  updated default branch via
  `harness git prepare sync_harness --prefix chore --approved` (recommended) or
  explicitly stay on the current branch.
- If already on a dedicated `chore/...` branch: ask to confirm syncing on this
  branch vs. opening a fresh branch.
- In `link` mode: note that inherited files are symlinks and ask whether to sync
  in place or on a dedicated branch.

### 3. Runner changes check
Show the active `runners` from `harness.config.json` and ask:
- Keep current runners as configured?
- Add or remove runner(s) (`t3-code`, `antigravity`, `opencode`, `generic`) before
  syncing? (If the user asks to change runners, confirm the exact new list
  before editing `harness.config.json`.)

### 4. Local edits in inherited files (critical data-loss guard)
If Phase 0 detected any inherited file modified locally (different from
`.harness/VENDOR["shared"]` or harness source):
- List every divergent file and its project sibling if it has one
  (`.agents/specs.md` -> `.agents/specs-project.md`,
  `.agents/skills/review-checklist/SKILL.md` -> `.agents/checkpoints-project.md`).
- Ask via native question before running `harness sync` (because `sync`
  overwrites active inherited files):
  - Inspect the diff and migrate local rules into the `-project.md` sibling
    first (recommended)
  - Let `harness sync` restore the inherited file and discard local edits
  - Abort and handle manually

## Phase 2 — Execute Sync & Classify Every Change

1. Confirm the exact command (`harness sync .`) and run it only after Phase 1
   answers are complete.
2. Capture the full `harness sync` output (`[copy]`, `[link]`, `[clean]`,
   `[warn]`, `[skip]`) and run read-only `git status --short` and
   `git diff --stat`.
3. Run `harness doctor . --strict` (without `--run-checks` yet) to detect any
   schema, version, or missing-file issues immediately.
4. Present a clear, change-by-change breakdown grouped into the buckets below,
   and **guide the user dynamically based only on what actually occurred**:

### Bucket A — Refreshed inherited assets (`[copy]` / `[link]`)
- Summarize what actually changed across `.agents/specs.md`,
  `.agents/skills/**`, `.opencode/{agents,commands}/*`, `init.sh`,
  `.harness/bin/validate.py`, `.harness/schema/*.json`, and `.harness/VENDOR`
  (for example: new skills added, updated review criteria, validator rule
  changes). No edits needed here; inherited files stay read-only.

### Bucket B — Automatically cleaned obsolete files (`[clean]`)
- List each file automatically removed because it was dropped from the harness
  manifest or from a removed runner (or legacy vendored `.harness/bin/harness`
  / `.harness/bin/harness_lib/`). Confirm to the user that only unmodified
  harness-owned files were deleted.

### Bucket C — Kept obsolete files with local edits (`[warn] obsolete inherited file has local changes, keeping: ...`)
- **Never delete or silently leave these unresolved.**
- For each kept file, summarize what local edits it contains and ask via native
  question:
  - Migrate the local content into a `-project.md` sibling or local project
    skill, then delete the obsolete file (recommended)
  - Keep it intentionally as a project-owned file
  - Inspect the full file before deciding

### Bucket D — Project-owned files needing reconciliation
`harness sync` never overwrites project-owned files (`AGENTS.md`,
`harness.config.json`, `opencode.json`, `.agents/{architecture,conventions,style,environment,status}.md`,
`-project.md`). Inspect whether the sync introduced changes that leave project
files stale — for example:
- Stale CLI paths (e.g. `.harness/bin/harness` -> machine-level `harness`).
- Runner removed (e.g. `opencode` removed from `runners` -> ask whether to
  delete or archive `opencode.json`) or runner added (configure new
  `opencode.json`).
- New `harness.config.json` fields, schema version bumps, or role options.
- Outdated doc router links in `AGENTS.md` (e.g. newly added core skills like
  `harness-sync` or removed root files).

For **every** suggested project-file update, show what would change and ask via
native question which updates to apply, inspect, or skip. Never edit
project-owned files without explicit user selection.

### Bucket E — Post-sync validator failures or warnings
If `harness doctor . --strict` reported any `[FAIL]` or `[WARN]`:
- Explain each failure/warning in plain language with the exact file and cause.
- Ask via native question how the user wants to resolve each item before
  editing anything.

## Phase 3 — Full Verification & Explicit Git Handoff

1. Run `./init.sh --strict` (full structure, vendor hashes, protected paths, and
   project checks) and report the exact pass/fail outcome.
2. Present a clean final summary of:
   - Inherited files updated / cleaned
   - Project-owned files reconciled (if any)
   - Any intentionally kept warnings or deferred follow-ups
3. Ask via native question what to do next:
   - Leave changes uncommitted in the working tree for manual review
   - Authorize an atomic commit via `harness git commit ... --approved`
   - Separately authorize `harness git push ... --approved` and
     `harness git pr ... --approved` targeting the repo's default branch
     (each git/GitHub operation requires its own explicit approval)

## What Must Never Happen

- Never run `harness sync`, edit project-owned files, delete kept obsolete
  files, or run `harness git ... --approved` without asking first via native
  questions.
- Never silently overwrite local edits in inherited docs without showing them
  and getting explicit consent.
- Never mix a harness sync into an active feature branch unless the user
  explicitly requests it after being warned.
- Never run raw mutating `git` or `gh` commands instead of
  `harness git ... --approved`.
