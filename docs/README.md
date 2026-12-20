# Harness CLI Documentation

> **Source-repository documentation only.** `docs/` lives exclusively in the
> harness source repository and is **always excluded from every target
> installation** (both `vendor` and `link` modes). Target repositories never
> receive a `docs/` directory or `.harness/docs/`.

This guide explains how the `harness` CLI works from first-time setup through
day-to-day Spec Driven Development (SDD) feature work and harness
self-verification.

All scripts under `bin/` and `bin/harness_lib/` use **Python 3.10+ standard
library only** (plus `bash`, `git`, `gh`, and optionally `gh-stack` for epic
stacks).

---

## End-to-End Lifecycle Flow

```mermaid
flowchart TD
    A["1. Machine setup: symlink bin/harness onto PATH"] --> B["2. Initialize target: harness init --mode link|vendor --runners ..."]
    B --> C["3. Maintain target: harness sync / harness doctor"]
    C --> D["4a. Prepare branch: harness git prepare --approved"]
    D --> E["4b. Lock tests: harness test-lock create & verify"]
    E --> P["4c. Preflight: harness preflight <feature>"]
    P --> F["4d. Run gate: ./init.sh (runs validate.py --run-checks)"]
    F --> G["4e. Commit: harness git commit --approved"]
    G --> H["4f. Push & PR: harness git push / pr --approved"]
    H --> I["4g. Epic stack sync: harness git sync-stack --approved"]
    I --> S["4h. Align base after squash merge: harness git sync-main --approved"]
    S -.-> C
    C --> W["Worktree flow: harness worktree create / clean --approved"]
    A -. "Harness source repo only" .-> J["5. Self-verify: ./init.sh --strict --check-protected-paths"]
```

### 1. Machine-Level CLI Installation (once per machine)

The `harness` CLI stays on your machine and is **never vendored** into target
repositories. Symlink `bin/harness` into a directory on your `PATH`:

```bash
mkdir -p ~/.local/bin
ln -sf /path/to/harness/bin/harness ~/.local/bin/harness
harness --version
```

`bin/harness` resolves its own real path (`Path(__file__).resolve()`), so it
always finds `bin/harness_lib/`, `templates/`, `adapters/`, and `schema/` in
the harness source checkout regardless of which directory you run it from.

### 2. Target Initialization

Initialize any target repository in `link` mode (default, recommended for local
work on macOS/Linux) or `vendor` mode (self-contained copy, recommended for CI
or Windows):

```bash
# Link mode (default)
harness init /path/to/target --name my-project --runners t3-code,opencode

# Vendor mode (self-contained)
harness init /path/to/target --name my-project --mode vendor --runners t3-code

# Optional project docs and overwrite flags
harness init . --runners antigravity --with data-model,data-sources --force
```

`--runners` accepts one or more of `t3-code`, `antigravity`, `opencode`, and
`generic` (comma-separated or repeated). In an interactive terminal (`TTY`),
omitting `--runners` prompts you to choose; in non-interactive shells,
`--runners` is required and `init` fails closed without writing any files.

#### What gets installed vs. machine-level vs. excluded

| Category | Link mode | Vendor mode | Notes |
| --- | --- | --- | --- |
| **Project-owned files** (`AGENTS.md`, `harness.config.json`, `feature_list.json`, `.agents/{architecture,conventions,style,environment,status}.md`, `progress/{current,history}.md`, `specs/_template/`, plus `opencode.json` for `opencode`) | Rendered copies | Rendered copies | Never overwritten by `sync`; `init --force` overwrites. |
| **Project sibling docs** (`.agents/specs-project.md`, `.agents/checkpoints-project.md`) | Created once | Created once | Never overwritten by `init --force` or `sync`. |
| **Inherited shared assets** (`init.sh`, `.agents/specs.md`, `.agents/skills/**`, selected runner adapter files) | Symlinks into source repo | Real copies (hashed in `.harness/VENDOR`) | Read-only in targets; `validate.py` fails on local edits in vendor mode. |
| **Validator & schemas** (`.harness/bin/validate.py`, `.harness/schema/*.json`) | Accessed through `.harness` symlink | Copied into `.harness/` | Standalone; `init.sh` runs `.harness/bin/validate.py`. |
| **Machine-level CLI** (`bin/harness`, `bin/harness_lib/`) | Stays in source repo (on `PATH`) | **Never copied** (stale copies are deleted on `sync`) | Run from machine `PATH`, never vendored. |
| **Always excluded** (`docs/`, `global-skills/`, `bin/selftest.py`, `templates/`, unselected adapters) | Never installed at `<target>/docs/` or `<target>/global-skills/` | Never installed at `<target>/docs/`, `.harness/docs/`, or `global-skills/` | Source-repository-only and machine-global assets. |

### 3. Syncing & Diagnosing Targets

After updating the harness source repository (or if an inherited file is
deleted or edited in a target), refresh shared assets without touching
project-owned files:

```bash
harness sync /path/to/target
```

- `sync` reads `runners`, `project`, and `description` from the target's
  `harness.config.json`, detects `link` or `vendor` mode, warns if vendored
  inherited files have local edits, refreshes all shared assets, removes any
  legacy vendored CLI copies, cleans up obsolete inherited files (unmodified
  files dropped from `.harness/VENDOR["shared"]` in vendor mode, or stale
  runner symlinks pointing into the harness repo in link mode; locally edited
  obsolete files are kept with a warning), and rewrites `.harness/VENDOR` in
  vendor mode.
- In vendor mode, `sync` also performs read-only git inspection and prints
  non-blocking `[warn]` lines when the target is on a protected branch (`main`,
  `master`, `development`, or `git.protected_branches`) or has uncommitted
  changes. It still refreshes shared assets and exits `0`.
- Both `init` and `sync` idempotently ensure `.gitattributes` contains
  `feature_list.json merge=harness-feature-list` (preserving existing content)
  and, when the target is inside a git repository, configure the repository-local
  merge driver (`merge.harness-feature-list.name` and
  `merge.harness-feature-list.driver = harness merge-driver feature-list %O %A %B`).
  Non-git targets skip the git config step cleanly. Commit `.gitattributes` so
  branch merges/rebases use the driver.
- Recommended vendor upgrade workflow: update the default branch → create a
  dedicated `chore/<name>` branch with
  `harness git prepare sync_harness --prefix chore --approved` → run
  `harness sync /path/to/target` → reconcile warnings and project files → run
  `./init.sh --strict` → open a PR and merge it into the default branch. Link
  mode only needs a branch/PR when tracked files or symlinks change.

To inspect a target installation without modifying anything:

```bash
harness doctor /path/to/target
harness doctor /path/to/target --run-checks --strict
```

- `doctor` runs the target's `.harness/bin/validate.py` (or `bin/validate.py`
  in the source repository) with `--doctor-checks`. Without `--run-checks`, it
  validates structure, config, shared docs, queue, locks, and bitácora; with
  `--run-checks`, it also executes `setup` and `checks` from
  `harness.config.json`.
- `--doctor-checks` adds non-blocking diagnostic `[WARN]` lines (exit `0`
  unless `--strict` is also passed) for: a placeholder
  `.agents/checkpoints-project.md`, linked git worktrees that are misplaced
  outside `$HARNESS_WORKTREES_ROOT/<repo>/<name>` (default
  `~/.agents/worktrees/<repo>/<name>`), missing/prunable, or already merged into
  the default branch, and `agents.roles` option sanity (`thought_level` /
  `variant`) including drift against `thought_level` mentions in
  `.agents/specs-project.md`. `./init.sh --strict` does not pass
  `--doctor-checks`, so freshly initialized targets are unaffected.

### External Feature Sources (`harness features`)

Targets may opt into a pluggable external queue through `feature_source` in
`harness.config.json` (`type`: `repo` default, `obsidian-kanban`, `notion`, or
`jira`, plus optional `status_map`/`field_map` and provider settings):

```bash
# Refresh local feature_list.json from the external source (repo is a no-op)
harness features pull [--target DIR] [--dry-run] [--json]

# Push local statuses back to the external source (approval-gated)
harness features push [--target DIR] [--feature NAME] [--dry-run] [--approved] [--json]
```

Pull preserves existing local `id` and local fields (`acceptance`, `notes`,
`sdd`, `effort`, ...) when matching by `external_id` or `name`, assigns the next
sequential integer id to new items, and writes a normalized `feature_list.json`
so validation and skills keep working offline. Push fails closed with `KO`
unless `--approved` or `--dry-run` is given. Supported providers:

- `obsidian-kanban`: local `.md` file (`path`) with `## Column` headings and
  `- [ ]` / `- [x]` cards; push moves/updates cards into the target column.
- `notion`: `database_id` queried via `POST <api_base>/databases/<id>/query`
  and updated via `PATCH <api_base>/pages/<page_id>` using `token_env`
  (default `NOTION_API_KEY`).
- `jira`: `base_url` plus `project_key` (or `jql`), querying
  `GET <base_url>/rest/api/3/search/jql` and transitioning issues via
  `POST <base_url>/rest/api/3/issue/<key>/transitions` with HTTP Basic auth from
  `email_env`/`token_env` (defaults `JIRA_EMAIL`/`JIRA_API_TOKEN`).

### 4. Feature Lifecycle Commands During SDD Work

During feature delivery, every state-changing git/GitHub operation goes through
`harness git ... --approved`, and test integrity is enforced through
`harness test-lock` plus `./init.sh`.

1. **Prepare a feature branch or epic stack layer** (clean tree required):
   ```bash
   # Standalone feature branch: feature/<name> from updated development/main/master
   harness git prepare user_login --remote origin --approved

   # Dedicated maintenance branch for harness upgrades (chore/<name>)
   harness git prepare sync_harness --prefix chore --remote origin --approved

   # Epic stack layer (requires gh-stack extension)
   harness git prepare user_login --initiative auth --remote origin --approved
   ```
   `--prefix` accepts `feature` (default), `chore`, `fix`, `docs`, or
   `refactor` and produces `<prefix>/<name>`. Pass `--base <branch>` to pin the
   base branch explicitly, `--target <dir>` to operate on another directory, or
   `--json` for machine-readable output.

2. **Lock tests and run the executable gate**:
   ```bash
   # test-generator hashes tests, specs/<NNN>_<name>/tests.md, and progress/tests_<name>.md
   harness test-lock create user_login \
     --files tests/test_login.py \
     --deleted tests/test_legacy_login.py

   # recreating an existing lock requires --reason (records revision audit trail)
   harness test-lock create user_login \
     --files tests/test_login.py \
     --reason "fix flaky fixture"

   # leader verifies lock before handing off to implementer
   harness test-lock verify user_login

   # pre-reviewer mechanical preflight (tasks, lock coverage, ./init.sh --strict)
   harness preflight user_login --target .

   # executable gate: validates structure, re-verifies in_progress locks, runs checks
   ./init.sh
   ./init.sh --strict --check-protected-paths
   ```
   `harness preflight <feature>` gates delegation to `reviewer`: it fails when
   any spec task is still `- [ ]`, when `test-lock verify` reports
   discrepancies or a changed/untracked test file (under `tests/`, `test/`,
   `__tests__/`, test-named files, or the feature's `tests.md`) is missing from
   the lock manifest, or when `./init.sh --strict` fails. Use `--skip-init` to
   skip the last check or `--json` for machine-readable output.
   `test-lock create` writes `revision: 1` and `recreations: []` on initial
   creation. It overwrites the manifest in place—there are no `--handoff` or
   `--overwrite` flags—and `progress/tests_<name>.md` and
   `specs/<NNN>_<name>/tests.md` are hashed automatically. Recreating an existing
   lock belongs exclusively to `test-generator`, fails closed without a
   non-empty `--reason "<why>"`, bumps `revision`, and appends the reason to
   `recreations` for `reviewer` audit.

3. **Create an atomic conventional commit** (after user approves the working tree):
   ```bash
   # Stage explicit paths
   harness git commit \
     --message "feat: add user login" \
     --files src/login.py tests/test_login.py \
     --approved

   # Or branch safely from HEAD first when reviewed work sits on a base branch
   harness git commit \
     --create-branch feature/user_login \
     --message "feat: add user login" \
     --all-tracked \
     --approved

   # Read newline-delimited paths from stdin (avoids zsh glob errors on [id] paths)
   printf '%s\n' 'web/app/elecciones/[id]/page.tsx' | \
     harness git commit \
       --message "fix: update election page" \
       --files-from-stdin \
       --approved

   # Commit already-staged index entries without running git add
   git add src/login.py
   harness git commit \
     --message "feat: add user login" \
     --staged \
     --approved
   ```
   Exactly one of `--files`, `--files-from-stdin`, `--staged`, or
   `--all-tracked` is required. Quote paths containing brackets or glob
   characters in `zsh` (e.g. `--files 'web/app/elecciones/[id]/page.tsx'`), or
   pass them through `--files-from-stdin`.

4. **Push the feature branch or stack** (refuses protected branches):
   ```bash
   # Standalone branch
   harness git push --remote origin --approved

   # Epic stack
   harness git push --remote origin --stack --approved
   ```

5. **Open or update the Pull Request** (conventional PR title required):
   ```bash
   # Standalone PR (--base required)
   harness git pr \
     --title "feat: add user login" \
     --body-file .git/PR_BODY.md \
     --base development \
     --approved

   # Stacked PR (--remote required with --stack)
   harness git pr \
     --title "feat: add user login" \
     --body-file .git/PR_BODY.md \
     --remote origin \
     --stack \
     --approved
   ```
   Before opening (non-stack or `--stack`), `pr` fails closed if the branch sits
   atop an unmerged local `feature/<parent>` that is not `done` in
   `feature_list.json` or still has leftover `progress/` artifacts. Without
   `--stack`, a trunk `--base` fails while an unmerged parent exists (target the
   parent branch or use `--stack`), and a parent `--base` requires an open PR for
   that parent branch.

6. **Reconcile an epic stack after upstream changes or merges**:
   ```bash
   harness git sync-stack --remote origin --approved
   ```

7. **Safely align a local base branch after a squash merge**:
   ```bash
   # Auto-selects sole remote and default branch; pass --remote/--branch to pin
   harness git sync-main --approved
   ```
   `sync-main` requires a clean tree, fetches the remote, and reports
   `up_to_date`, `fast_forward`, or `squash_aligned` (when every local change is
   already contained upstream: identical tree, no `+` patches in `git cherry`,
   or a zero-diff `git merge-tree`). Genuinely unmerged local commits fail
   closed with `KO` and leave the local branch untouched, replacing raw
   `git reset --hard`.

8. **Create and clean isolated worktrees**:
   ```bash
   # Creates ~/.agents/worktrees/<repo>/<name> (or $HARNESS_WORKTREES_ROOT),
   # copies harness.config.json worktree_copy paths (e.g. .env) and runs setup
   harness worktree create user_login --target . --json

   # Inspect what would be removed, then remove clean merged/orphaned worktrees
   harness worktree clean --target . --dry-run
   harness worktree clean --target . --approved
   ```
   `worktree create` defaults the branch to `feature/<name>` (reusing an
   existing local branch when it is not checked out elsewhere), skips missing
   `worktree_copy` entries with a notice, and supports `--base`, `--branch`,
   `--root` and `--skip-setup`. `worktree clean` only removes clean linked
   worktrees whose branch is merged into the default branch or whose path is
   stale; it never touches the main/active worktree and skips dirty worktrees.

> **Approval gate:** `--approved` is never implied. Each subcommand (`prepare`,
> `commit`, `push`, `pr`, `sync-stack`, `sync-main`) requires separate explicit
> user permission and exits non-zero with `KO: <reason>` whenever a safety
> check fails.

### 5. Harness Source Self-Verification

Inside the harness source repository itself (`feature_queue: false`), verify
all assets, protected paths, and offline behavioral scenarios with:

```bash
./init.sh --strict --check-protected-paths
```

`./init.sh` runs `bin/validate.py . --run-checks --strict --check-protected-paths`,
which in turn executes `python3 bin/selftest.py` (configured in
`harness.config.json`). You can also run the self-test directly:

```bash
python3 bin/selftest.py
```

---

## Module & Architecture Map

```mermaid
flowchart LR
    CLI_ENTRY["bin/harness (thin entry point)"] --> CLI["bin/harness_lib/cli.py"]
    CLI --> CONST["constants.py"]
    CLI --> INST["install.py"]
    CLI --> LOCK["test_lock.py"]
    CLI --> PRE["preflight.py"]
    CLI --> GIT["git_ops.py"]
    CLI --> WT["worktree.py"]
    CLI --> MERGE["merge_driver.py"]
    CLI --> FS["feature_sources.py"]
    CLI -. "doctor (subprocess)" .-> VAL["bin/validate.py (standalone)"]
    INST --> CONST
    INST --> MERGE
    INST --> FILES["files.py"]
    FILES --> CONST
    PRE --> LOCK
    INIT_SH["init.sh (target & source)"] --> VAL
    SELF["bin/selftest.py (offline tests)"] --> CLI_ENTRY
    SELF --> VAL
    SELF --> INIT_SH
```

| Script | Scope | Role |
| --- | --- | --- |
| `bin/harness` | Machine-level CLI | Executable entry point; disables bytecode, adds `bin/` to `sys.path`, calls `harness_lib.cli.main()`. |
| `bin/harness_lib/__init__.py` | Machine-level CLI | Package marker for `harness_lib`. |
| `bin/harness_lib/cli.py` | Machine-level CLI | Top-level `argparse` router (`init`, `sync`, `doctor`, `test-lock`, `preflight`, `git`, `merge-driver`, `worktree`, `features`). |
| `bin/harness_lib/constants.py` | Machine-level CLI | Version, source paths, valid runners, template/shared file lists, deduplication helpers. |
| `bin/harness_lib/files.py` | Machine-level CLI | Template rendering, copying, symlinking, and `.gitignore` / `.gitattributes` updates. |
| `bin/harness_lib/install.py` | Machine-level CLI | Target `init`/`sync` orchestration, runner parsing, `.harness/VENDOR` hashes, mode detection, local merge-driver git config. |
| `bin/harness_lib/merge_driver.py` | Machine-level CLI | Deterministic `feature_list.json` git merge driver keyed by feature `id`. |
| `bin/harness_lib/test_lock.py` | Machine-level CLI | Creates and verifies SHA-256 test-handoff manifests (`progress/tests_<feature>.lock.json`). |
| `bin/harness_lib/preflight.py` | Machine-level CLI | Pre-reviewer checks: checked spec tasks, full test-lock verification and changed-test coverage, and `./init.sh --strict`. |
| `bin/harness_lib/git_ops.py` | Machine-level CLI | Deterministic, approval-gated `git` and `gh` / `gh-stack` operations. |
| `bin/harness_lib/worktree.py` | Machine-level CLI | Deterministic worktree creation (`worktree_copy`, `setup`) and approved cleanup of clean merged/orphaned worktrees. |
| `bin/harness_lib/feature_sources.py` | Machine-level CLI | Pluggable external feature sources (`obsidian-kanban`, `notion`, `jira`; `repo` default) with pull materialization and approval-gated push. |
| `bin/validate.py` | Source & targets (`.harness/bin/validate.py`) | Standalone structural validator, lock verifier, protected-path guard, and check runner. |
| `bin/selftest.py` | Source repo only | Offline end-to-end behavioral test suite using temporary directories. |

---

## Per-Script Documentation Index

- [`bin/harness`](scripts/harness.md) — Executable CLI wrapper
- [`bin/validate.py`](scripts/validate.md) — Standalone harness validator and check runner
- [`bin/selftest.py`](scripts/selftest.md) — Offline behavioral self-test suite
- [`bin/harness_lib/__init__.py`](scripts/harness_lib_init.md) — `harness_lib` package overview
- [`bin/harness_lib/cli.py`](scripts/cli.md) — Subcommand parser and command handlers
- [`bin/harness_lib/constants.py`](scripts/constants.md) — Version, paths, runners, and asset manifests
- [`bin/harness_lib/files.py`](scripts/files.md) — Rendering, file copy, symlink, and `.gitignore` helpers
- [`bin/harness_lib/install.py`](scripts/install.md) — Installation, sync, mode detection, and vendor manifest logic
- [`bin/harness_lib/merge_driver.py`](scripts/merge_driver.md) — Deterministic `feature_list.json` git merge driver
- [`bin/harness_lib/test_lock.py`](scripts/test_lock.md) — SHA-256 test-handoff lock creation and verification
- [`bin/harness_lib/preflight.py`](scripts/preflight.md) — Pre-reviewer tasks, test-lock coverage, and strict init gate
- [`bin/harness_lib/git_ops.py`](scripts/git_ops.md) — Approval-gated deterministic `git` and `gh` executor
- [`bin/harness_lib/worktree.py`](scripts/worktree.md) — Worktree creation, local file copy, setup, and approved cleanup
- [`bin/harness_lib/feature_sources.py`](scripts/feature_sources.md) — Pluggable external feature sources and queue sync

---

## Maintenance Rule

Whenever any script under `bin/` or `bin/harness_lib/` is added, modified, or
removed, update this file and the matching doc in `docs/scripts/` **in the same
change** (see [`../AGENTS.md`](../AGENTS.md) and
[`../.agents/conventions.md`](../.agents/conventions.md)).
