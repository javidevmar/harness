# `bin/harness_lib/install.py`

Source file: [`bin/harness_lib/install.py`](../../bin/harness_lib/install.py)

## Purpose

Implements target installation (`init`), shared-asset synchronization (`sync`),
runner validation, install-mode detection, divergent-file warnings, and
`.harness/VENDOR` SHA-256 manifest generation.

## Where It Runs

- **Machine-level CLI only** (imported by `cli.py`).
- **Never vendored** into target repositories.

## Key Exports / Functions

| Symbol / Function | Parameters & Behavior |
| --- | --- |
| `PROJECT_SIBLINGS` | Maps inherited docs to their project-owned siblings: `.agents/specs.md -> .agents/specs-project.md` and `.agents/skills/review-checklist/SKILL.md -> .agents/checkpoints-project.md`. |
| `parse_runners(values)` | Splits comma-separated or repeated `--runners` values, preserves order without duplicates, and raises `SystemExit` if empty or containing any runner not in `VALID_RUNNERS`. |
| `parse_with(values)` | Splits comma-separated or repeated `--with` values into a clean list of optional doc keys. |
| `shared_hashes(target, runners)` | Computes SHA-256 digests of every installed shared asset (`shared_pairs_for_runners`), `.harness/bin/validate.py`, and `.harness/schema/*.json`. Never hashes or includes `docs/` or the CLI. |
| `read_vendor_marker(target)` | Reads an existing `.harness/VENDOR` manifest JSON before syncing, returning `{}` if absent or unreadable. |
| `cleanup_obsolete_vendor_shared(target, old_shared, keep_paths)` | Compares previous `.harness/VENDOR["shared"]` keys against the active `keep_paths` set. Deletes obsolete regular files only when their current SHA-256 matches the saved digest (pruning empty intermediate directories), warns and keeps locally modified files, and ignores path-escape entries. |
| `cleanup_obsolete_link_shared(target, runners)` | Unlinks stale runner symlinks (from unselected runners in `RUNNER_SHARED`) that point into `ROOT` and prunes empty parent directories, leaving project-owned files untouched. |
| `write_vendor_marker(target, runners)` | Writes `.harness/VENDOR` JSON containing `mode: "vendor"`, `harness_version`, `updated` date, `runners`, and `shared` SHA-256 map. |
| `prepare_vendor_harness_dir(target, force)` | Prepares `.harness/` for vendor mode; unlinks a `.harness` symlink only when `force=True`, otherwise fails closed. |
| `warn_vendor_sync_git_state(target, config=None)` | Read-only git inspection used before vendor `sync` (never mutates git; silently no-ops outside a git worktree or when `git` is missing). Prints a non-blocking `[warn]` when the current branch is protected (`main`, `master`, `development`, plus `git.protected_branches` from `config`) or when `git status --porcelain` reports uncommitted changes. |
| `warn_divergent_shared(target, runners)` | Compares vendored inherited files against `ROOT` and prints `[warn]` lines listing modified files and their `-project.md` siblings before `sync` overwrites them. |
| `install_shared(target, mode, runners, force_shared)` | Refuses any path matching `is_excluded_source_path()`. In `link` mode, links `.harness -> ROOT`, symlinks active shared pairs, and runs `cleanup_obsolete_link_shared()`. In `vendor` mode, reads the previous manifest, copies active shared pairs plus `_harness_payload()` (`bin/validate.py` and `schema/*.json` only), deletes legacy `.harness/bin/harness` / `harness_lib/`, runs `cleanup_obsolete_vendor_shared()`, and writes `.harness/VENDOR`. |
| `configure_feature_list_merge_driver(target)` | When `target` is inside a git worktree (detected with `git -C target rev-parse --is-inside-work-tree`; silently no-ops outside git or when `git` is missing), idempotently sets repository-local `merge.harness-feature-list.name` and `merge.harness-feature-list.driver = harness merge-driver feature-list %O %A %B`, printing `[config] <key>` only when changed. |
| `install(target, mode, runners, name, description, force_project, force_shared, with_optional)` | Orchestrates a full target install or sync: renders `PROJECT_TEMPLATES`, `RUNNER_TEMPLATES`, `PROJECT_DOC_TEMPLATES` (siblings), copies `specs/_template`, writes requested `--with` optional docs, calls `install_shared()`, calls `ensure_gitignore()`, `ensure_gitattributes()` and `configure_feature_list_merge_driver()`, and ensures `init.sh` is executable (`chmod +x`). |
| `detect_mode(target)` | Returns `"self"` (`target == ROOT`), `"link"` (`.harness` is a symlink), `"vendor"` (`.harness/VENDOR` or legacy `.harness/bin/validate.py` exists), or `None`. |
| `read_config(target)` | Safely reads `<target>/harness.config.json`, returning `{}` if missing or unreadable. |

### Internal Payload & Exclusion Guarantees

`_harness_payload()` explicitly returns only `bin/validate.py` and
`schema/*.json`, and `install_shared()` enforces `is_excluded_source_path()`
against `EXCLUDED_SOURCE_PATHS` (`docs`, `global-skills`, `bin/harness`,
`bin/harness_lib`, `bin/selftest.py`). Those source-only and user-global paths
can never be copied or linked into targets, and `<target>/docs/` or
`<target>/global-skills/` are never created in either `vendor` or `link` mode.

## Inputs, Outputs & Exit Codes / Failure Modes

- **Outputs**: Prints installation header, file operations (`[create]`,
  `[copy]`, `[link]`, `[skip]`, `[clean]`, `[write]`, `[config]`, `[warn]`),
  and writes `.harness/VENDOR` in vendor mode.
- **Fail-closed errors (`SystemExit`)**:
  - Empty or unknown `--runners` value.
  - Unknown `--with` optional doc name.
  - Missing shared source file in `ROOT`.
  - Any shared or payload path matching `EXCLUDED_SOURCE_PATHS`.
  - Attempting to convert a linked `.harness` into vendor mode without `--force`,
    or encountering a non-directory `.harness` file.

## Dependencies / Relationships

- **Called by**: `cli.py` (`cmd_init`, `cmd_sync`).
- **Calls**: `constants.py`, `files.py`, and `merge_driver.py` (shared driver
  constants).

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness_lib/cli.py`](cli.md)
- [`bin/harness_lib/constants.py`](constants.md)
- [`bin/harness_lib/files.py`](files.md)
- [`bin/harness_lib/merge_driver.py`](merge_driver.md)
