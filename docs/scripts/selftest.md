# `bin/selftest.py`

Source file: [`bin/selftest.py`](../../bin/selftest.py)

## Purpose

Offline end-to-end behavioral test suite for the harness source repository. It
exercises the CLI, installer, validator, test-lock lifecycle, feature_list.json
merge driver, deterministic git operations, worktree create/clean behavior,
external feature sources (Obsidian Kanban + local mock Notion/Jira servers), and
`harness doctor` hygiene warnings inside isolated temporary directories with no
external network or GitHub API calls.

## Where It Runs

- **Source repository only** (configured as the required check in the source
  repo's `harness.config.json` and executed by `./init.sh`).
- **Never installed** into target repositories.

## CLI / Entry Points & Flags

```bash
python3 bin/selftest.py
```

Takes no CLI flags. Runs all scenario functions sequentially inside a single
`tempfile.TemporaryDirectory(prefix="harness-selftest-")`.

### Test Scenarios Covered

| Scenario Function | What It Verifies |
| --- | --- |
| `check_schema_and_helpers()` | `validate.referenced_requirements()` range expansion (`R1–R3`, `R4-R5`) and JSON syntax of every `schema/*.json` file. |
| `check_runner_selection(base)` | `harness init` fails closed without `--runners` in non-interactive mode and rejects unknown runner names without writing any files. |
| `check_t3_code_vendor(base)` | Full `t3-code` vendor install, `.harness/VENDOR` hashes, CLI exclusion (no `.harness/bin/harness` or `harness_lib`), stale CLI cleanup on `sync`, empty-checks gate failure, project-owned file preservation, local inherited-doc tamper detection, and restoration via `sync`. |
| `check_antigravity_link(base)` | `antigravity` link install, `.harness` and shared file symlinks, strict gate, and recovery after losing `.harness` or carrying a broken shared symlink. |
| `check_opencode(base)` | Both `vendor` and `link` installs for `opencode` (`opencode.json`, five agents, two commands, no `github-handler`, no `harness-orchestrator`), missing-file failure, and mode-preserving restoration via `sync`. |
| `check_generic(base)` | `generic` link install installs core shared skills only (no OpenCode files, no orchestrator skill) and passes `init.sh --strict`. |
| `check_optional_project_docs(base)` | Deleting the optional `.agents/style.md` and `.agents/status.md` stubs from an initialized target still passes `validate.py --strict` with `0 warning(s)`. |
| `check_combined(base)` | Multi-runner install (`t3-code,antigravity,opencode`) deduplicates `harness-orchestrator/SKILL.md` in `.harness/VENDOR["shared"]`. |
| `check_docs_excluded(base)` | Verifies `EXCLUDED_SOURCE_PATHS` / `is_excluded_source_path()` and asserts `docs/` and `global-skills/` (`harness-init`) are never installed in `vendor` or `link` mode across both `init` and `sync`, while confirming project-level `harness-sync` is installed. |
| `check_obsolete_cleanup(base)` | Verifies manifest-diff cleanup on `sync`: in vendor mode deletes unmodified obsolete inherited files and removed-runner files (pruning empty dirs), preserves locally edited obsolete files with `[warn]`, ignores path escapes, and never touches local project skills or `opencode.json`; in link mode unlinks stale runner symlinks pointing into `ROOT`. |
| `check_vendor_sync_git_state(base)` | Verifies non-blocking vendor `sync` git-state warnings: clean `main` warns only about the protected branch, an untracked file adds the uncommitted-changes warning, and clean `chore/sync_harness` prints neither warning while `sync` still exits `0`. |
| `check_test_lock(base)` | `test-lock create` and `verify`, initial lock `revision: 1`/`recreations: []`, fail-closed recreation without `--reason` (with actionable `--overwrite`/`--handoff` hint), recreation with `--reason` bumping `revision` and recording the audit entry while still verifying, auto-inclusion of `specs/<NNN>_<name>/tests.md` and `progress/tests_<name>.md`, single-byte tamper detection on tests and handoff, `--deleted` resurrection detection, path-escape rejection, and `done` leftover-artifact rejection. |
| `check_preflight(base)` | `harness preflight` fails on an unchecked `tasks.md` task, fails when a modified test file in `git diff` is missing from the lock manifest, and exits `0` with JSON `status: "OK"` when tasks are checked, modified test files are locked, and `./init.sh --strict` passes. |
| `check_sdd_invariants(base)` | Validator enforcement of spec folder presence, `## Slice` and its four labels, `## Dependencies` and its three labels, `tests.md` requirement coverage, and checked tasks at `done`. |
| `check_efforts(base)` | `quick` effort lane (no spec required, rejects `sdd: true`, requires `acceptance`), invalid effort rejection, `agents.roles.<role>.options` type validation, and `agents.tournament` validation (`candidates` in `1..3`, valid `efforts`, non-empty `profiles`). |
| `check_parallel(base)` | `max_features_in_progress > 1`, `progress/active/<name>.md` non-empty validation, and concurrency cap enforcement. |
| `check_orphan_progress(base)` | `validate.py` accepts transient progress artifacts for `spec_ready`, `in_progress`, and `blocked` features, but fails on orphan `progress/{spec,tests,impl,review}_<name>.md`, `progress/tests_<name>.lock.json`, and `progress/active/<name>.md` for `done`, `pending`, or unknown features. |
| `check_protected_paths(base)` | `--check-protected-paths` fails on modified/untracked files matching `agents.protected_paths` and ignores unrelated paths. |
| `check_feature_list_merge_driver(base)` | `init`/`sync` write idempotent `.gitattributes` rules (preserving content) and configure local git merge-driver config in git repos while non-git targets still get `.gitattributes`; real `git merge` and `git rebase` of branches appending features, advancing statuses and editing different fields merge cleanly with sorted ids and status precedence; a same-field conflict fails closed without corrupting `<ours>` and git reports a conflict. |
| `check_git_cli(base)` | Offline bare remote + clone testing `harness git prepare` (including `--prefix chore` producing `chore/sync_harness` and rejecting an invalid `--prefix bad`), `commit` (conventional format, `--create-branch`, protected-branch and duplicate-branch refusals, `--files-from-stdin` with a bracketed `[id]` path and empty-stdin refusal, `--staged` with nothing-staged refusal, and conflicting staging flags refusal), and `push` (protected-branch refusal, merged-PR branch refusal via offline mock `gh`, open-PR allowance, and `--approved` gate). |
| `check_git_pr_parent_guard(base)` | Offline repo + stub `gh` testing `harness git pr` parent guard: refuses (`KO`) when `feature/child` sits atop `feature/parent` whose status is `in_progress`, when `feature/parent` is `done` but has leftover `progress/impl_parent.md`, when `feature/child` targets `--base main` while `feature/parent` is unmerged, and when targeting `--base feature/parent` without an open parent PR; succeeds (`OK`) when the parent is `done`, clean, and has an open PR targeted as `--base feature/parent`. |
| `check_git_sync_main(base)` | Offline bare remote + local/upstream clones testing `harness git sync-main`: fails closed without `--approved` and on a dirty tree; fast-forwards cleanly (`mode: "fast_forward"`, then `up_to_date`); safely aligns after a simulated squash merge on `origin/main` plus a follow-up commit (`mode: "squash_aligned"`); and refuses with `KO` leaving local `main` untouched when local commits are genuinely unmerged. |
| `check_worktree_cli(base)` | `validate.py` rejection of `worktree_copy` path escapes; `harness worktree create` under `<root>/<repo>/<name>` copying gitignored `.env`, skipping missing optional paths, and running `setup`; invalid name refusal; `worktree clean --dry-run` listing merged/orphaned worktrees without deleting; fail-closed clean without `--approved`; and `clean --approved` removing clean merged/orphaned worktrees while refusing dirty linked worktrees. |
| `check_doctor_hygiene(base)` | `harness doctor` exits `0` with non-blocking `[WARN]` messages for a placeholder `.agents/checkpoints-project.md`, invalid `agents.roles` `thought_level`/`variant` options, `thought_level` drift against `.agents/specs-project.md`, and misplaced or branch-merged linked git worktrees; clean targets and clean git repos report `0 warning(s)`. |
| `check_feature_sources(base)` | `feature_source` validator rejects invalid `type` and missing required provider fields; Obsidian Kanban `harness features pull` materializes a valid `feature_list.json`, `push` fails closed without `--approved`, and `push --approved` moves the card to the Done column; offline mock Notion and Jira HTTP servers verify `pull` materializes titles, statuses, descriptions, external IDs/URLs, and mapped fields. |

## Inputs, Outputs & Exit Codes / Failure Modes

- **Inputs**: Uses the current harness source tree (`bin/harness`,
  `bin/validate.py`, `schema/`, `templates/`, `adapters/`, `.agents/`) plus a
  loopback-only stdlib mock HTTP server for Notion/Jira pull checks.
- **Outputs**: Prints one `selftest: <scenario>` progress line per check and a
  final `selftest: OK (...)` summary line.
- **Exit codes**:
  - `0` — all assertions passed.
  - Non-zero (Python `AssertionError` traceback) — first failing assertion with
    captured command stdout/stderr.
- **Safety**: Mutates nothing outside its `TemporaryDirectory`; only binds a
  loopback mock HTTP server and makes no external network calls.

## Dependencies / Relationships

- **Called by**: `./init.sh` (via `harness.config.json` checks) and developers
  running `python3 bin/selftest.py`.
- **Calls**: `bin/harness`, `bin/validate.py` (both subprocess and direct
  import of `referenced_requirements`), target `init.sh`, and local `git`.

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness`](harness.md)
- [`bin/validate.py`](validate.md)
- [`bin/harness_lib/git_ops.py`](git_ops.md)
- [`bin/harness_lib/worktree.py`](worktree.md)
