---
name: harness-init
description: "Interactive, zero-assumption onboarding guide for installing the portable SDD harness v2 into any repository with the machine-level harness CLI. Use whenever the user wants to initialize, install, bootstrap, or add the SDD harness to a new or existing project, set up harness.config.json and .agents/ docs, or configure runners (t3-code, antigravity, opencode, generic) — even if they only say 'pon el arnés aquí', 'set up the harness in this repo', 'bootstrap SDD here', or 'configure this project for harness'."
---

# Harness Init (Guided, Zero-Assumption Onboarding)

This skill is installed **globally at the user level** so any agent can guide
the user through installing the SDD harness into a repository that does not yet
have harness skills.

## Core Rule: Never Assume — Always Ask with Native Questions

Installing a harness touches git branches, `.gitignore`, runner configs, project
constitutions, and CI check commands. Guessing any of these silently creates
wrong runner adapters, overwrites project docs, or runs on the wrong branch —
far harder to untangle later than asking upfront.

Therefore:
- **Never assume** the install mode, runners, branch strategy, overwrite policy,
  project metadata, checks, model routing, or git actions.
- **Always use the host's native structured question tool** (for example
  `ask_question` in Antigravity / T3 Code, or the active runtime's native
  multi-choice / user-input tool) for every decision point. Put the recommended
  option first with a brief reason why. Fall back to plain numbered questions
  only if the active runtime provides no native question tool.
- **Inspect read-only first** to surface real facts from the repo as concrete
  choices, then wait for the user's explicit answers before running any
  state-changing command or editing any file.

## Phase 0 — Read-Only Pre-Flight Discovery

Run read-only checks only; do not write files or mutate git yet.

1. **Machine-level CLI check**:
   - Run `which harness` and `harness --version`.
   - The `harness` CLI lives at the machine level only (never vendored into
     targets). If `harness` is not on `PATH`, stop and explain how to symlink
     `<harness-repo>/bin/harness` into `~/.local/bin/harness`, then ask the user
     via native question whether they want to set up the symlink now or abort.
2. **Target repository inspection**:
   - Check whether the target directory exists, whether it is a git repository,
     current branch, default/base branch (`development`, `main`, or `master`),
     and `git status --porcelain`.
   - Check for pre-existing harness or agent files: `.harness/`,
     `harness.config.json`, `AGENTS.md`, `opencode.json`, `init.sh`,
     `.agents/`, `feature_list.json`, `progress/`, `specs/`.
3. **Stack & check-command discovery (for suggestions only)**:
   - Inspect manifests (`package.json`, `pyproject.toml`, `Cargo.toml`,
     `go.mod`, `Makefile`, monorepo workspaces) to detect candidate test, lint,
     typecheck, and build commands plus existing documentation. Keep these as
     **options to present**, never as silent defaults.

## Phase 1 — Mandatory Interactive Questionnaire

Ask the user with native structured questions (batching independent choices
cleanly where the tool supports multiple questions per call). Never skip a
decision just because a sensible default seems obvious.

### 1. Existing installation guard (only if `.harness/` or `harness.config.json` exists)
Stop before anything else and ask:
- Switch to `harness-sync` to refresh shared assets instead of re-initializing?
- Inspect existing files first before deciding?
- Re-run `harness init` (and if so, keep existing project files or pass `--force`)?

### 2. Target path & git branch strategy
- Confirm the exact target directory.
- If the target is an existing git repository:
  - Ask whether to prepare a dedicated branch from the updated default branch
    first (recommended: `harness git prepare init_harness --prefix chore --approved`
    -> `chore/init_harness`), work on the current branch, or inspect git state
    first.
  - If the working tree is dirty, report the dirty paths and ask how the user
    wants to proceed before touching git.

### 3. Install mode (`vendor` vs `link`)
Explain the tradeoff in one line and ask explicitly:
- **`vendor`**: self-contained copies of shared assets + `.harness/bin/validate.py`
  + `.harness/schema/*.json` + `.harness/VENDOR` (tracked in git; works in CI,
  other machines, and teams).
- **`link`**: symlinks into the local harness source repo (`.harness/` is
  gitignored; ideal for solo local macOS/Linux repos that track source edits
  live).

### 4. Runners (`--runners`, multi-select)
`harness init` requires explicit runner selection and never defaults silently.
Ask the user to pick one or more:
- `t3-code` — installs `harness-orchestrator` skill for native T3 Code delegation
- `antigravity` — installs `harness-orchestrator` skill for native Antigravity delegation
- `opencode` — installs `.opencode/{agents,commands}/` (5 roles, 2 commands) + `opencode.json`
- `generic` — core constitution, skills, and validator only (no runner extras)

### 5. Project identity & optional docs (`--with`)
- Confirm `--name` (suggest detected folder/package name) and one-line
  `--description`.
- Ask **explicitly Yes or No for each optional doc** (never skip silently):
  - `data-model` (`.agents/data-model.md`) — Yes / No
  - `data-sources` (`.agents/data-sources.md`) — Yes / No

### 6. Conflict policy (only if project-owned files like `AGENTS.md` or `.agents/*.md` already exist)
List the exact colliding files and ask:
- Additive install (skip existing project-owned files and reconcile manually — recommended)
- Overwrite project-owned files with `--force` (note: `-project.md` siblings are never overwritten)
- Abort and review manually

## Phase 2 — Command Preview & Execution

1. Show the exact command(s) to be executed — for example:
   ```bash
   # Only if user explicitly approved branch preparation
   harness git prepare init_harness --prefix chore --target <dir> --approved

   harness init <dir> --name "<name>" --description "<desc>" \
     --mode <vendor|link> --runners <r1,r2> [--with ...] [--force]
   ```
2. Ask for explicit confirmation via native question before running.
3. Run the confirmed command(s) and show a clear summary of what was created,
   copied/linked, skipped, or warned (including any `.gitignore` warning for
   `.harness/` in `vendor` mode).

## Phase 3 — Guided Post-Init Configuration (Still Zero Assumptions)

After `harness init` completes, the target has placeholders (`TODO`) and empty
`checks` (which fails `./init.sh`). Guide the user through **every required and
optional configuration field** using native structured questions.

**Mandatory per-field rule for optional fields:** never collapse all optional
fields into a single "skip optional settings?" shortcut, and never silently
leave an optional capability off or on by assumption. Ask an explicit **Yes /
No** (or concrete choice) native question **for each optional field
individually** (batching independent questions cleanly across calls so the user
consciously accepts or declines every one):

1. **Verification checks (`harness.config.json` `checks`)**:
   - Present the commands discovered in Phase 0 as multi-select options plus a
     custom option.
   - Ask which commands should run in `./init.sh`, whether each is `required`,
     and any custom `timeout`.
2. **Optional `harness.config.json` fields (explicit Yes / No per field)**:
   - **`setup`**: Do you want pre-check setup commands before `checks`? (Yes → specify / No)
   - **`language`**: Keep English (`en`) for project-owned docs or set another language (e.g. `es`)?
   - **`paths`**: Keep default harness paths (`feature_list.json`, `specs`, `progress`, `.agents`) or customize any?
   - **`git.protected_branches`**: Add extra protected branches beyond `main`/`master`/`development`? (Yes → list / No)
   - **`agents.max_features_in_progress`**: Keep `1` (strictly serial) or enable parallel independent features (`> 1`)?
   - **`agents.protected_paths`**: Protect read-only paths with `--check-protected-paths` (e.g. migrations, infra, lockfiles)? (Yes → list globs / No)
   - **`agents.roles`**: Pin explicit `provider` / `model` / `options` per role (`leader`, `spec_author`, `test_generator`, `implementer`, `reviewer`) or keep default `tier` routing? Never copy model settings from another repo unless explicitly asked.
   - **`agents.tournament`**: Enable Best-of-N parallel `implementer` candidates (2–3 coding candidates judged in one pass by `reviewer`)? (Yes → confirm `candidates` `2` or `3`, `efforts`, `profiles` / No)
   - **`sdd` overrides**: Keep strict SDD defaults (`default: true`, human spec + commit approval) or customize?
3. **Project-owned documentation**:
   - Ask how the user wants to populate `AGENTS.md`,
     `.agents/{architecture,conventions,style,environment,status}.md`,
     `.agents/specs-project.md`, `.agents/checkpoints-project.md` (and
     `opencode.json` if `opencode` is enabled):
     - Draft from the codebase now and review section by section
     - Fill only the essentials (`AGENTS.md` + `harness.config.json`) now
     - Leave generated templates for manual editing later
4. **`.gitignore` reconciliation (if `vendor` mode warned about `.harness/`)**:
   - Ask before removing `.harness/` from `.gitignore` so vendored files can be
     committed.
5. **Existing project files preserved during additive init**:
   - If `AGENTS.md` or another project-owned file was skipped, show the key
     harness sections missing from it and ask whether to merge them interactively
     or leave it untouched.

## Phase 4 — Gate Verification & Explicit Handoff

1. Run `harness doctor <dir> --strict` and `./init.sh --strict`.
2. If any failure or warning remains, explain each one clearly and ask the user
   via native question how they want to resolve it.
3. Once green, present a concise summary of every created/modified file and ask
   via native question what to do next:
   - Stop here so the user can inspect the uncommitted working tree
   - Authorize an atomic commit via `harness git commit ... --approved`
   - After commit, authorize push / PR separately (never combine or assume git
     approvals)

## What Must Never Happen

- Never run `harness init`, `harness git ... --approved`, or edit repo files
  before the user has answered and confirmed.
- Never silently pick `vendor` vs `link`, runners, checks, models, branches, or
  any optional field (`--with`, `setup`, `language`, `paths`,
  `protected_branches`, `max_features_in_progress`, `protected_paths`, `roles`,
  `tournament`, `sdd`).
- Never copy `bin/harness`, `bin/harness_lib/`, `docs/`, or `global-skills/`
  into a target repository.
- Never run raw mutating `git` or `gh` commands instead of
  `harness git ... --approved`.
