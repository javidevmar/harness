# `bin/harness_lib/worktree.py`

Source file: [`bin/harness_lib/worktree.py`](../../bin/harness_lib/worktree.py)

## Purpose

Deterministic, approval-gated git worktree lifecycle for the harness. It creates
isolated worktrees under a predictable root, bootstraps local-only files
(`worktree_copy`, such as gitignored `.env`) and runs the project's `setup`
commands; and it prunes/removes clean linked worktrees whose branch is merged or
whose path is stale without ever force-deleting dirty worktrees.

## Where It Runs

- **Machine-level CLI only** (registered under `harness worktree ...` via
  `cli.py`; also runnable standalone via
  `python3 bin/harness_lib/worktree.py ...`).
- **Never vendored** into target repositories.

## CLI / Entry Points & Flags

### `harness worktree create` (`worktree_create`)

```bash
harness worktree create <name> [--base REF] [--branch BRANCH] \
                         [--target DIR] [--root DIR] [--skip-setup] [--json]
```

| Flag | Default | Description |
| --- | --- | --- |
| `name` | *(required)* | Safe worktree slug matching `^[a-z0-9][a-z0-9_-]*$` (no path traversal). |
| `--target DIR` | `.` | Source git repository checkout (also read for `harness.config.json`). |
| `--root DIR` | `$HARNESS_WORKTREES_ROOT` or `~/.agents/worktrees` | Worktrees root; destination is `<root>/<repo_name>/<name>`. |
| `--base REF` | current `HEAD` (or `development`/`main`/`master` when `HEAD` is unborn) | Commit/ref to start a new branch from. |
| `--branch BRANCH` | `feature/<name>` | Branch to create, or reuse if an existing local branch is not checked out elsewhere. |
| `--skip-setup` | `false` | Create the worktree and copy files without running `setup`. |
| `--json` | `false` | Emit pure JSON (`{"status": "OK", ...}` / `{"status": "KO", "reason": "..."}`). |

Behavior:

- Fails closed on invalid names, non-git targets, existing destinations, invalid
  branch names, missing base refs, or a branch already checked out in another
  worktree.
- Reads `worktree_copy` (default `[]`) and `setup` (default `[]`) from
  `harness.config.json` in the target repository.
- Copies each `worktree_copy` relative path (files or directories) from the
  source checkout into the new worktree using filesystem copy (so gitignored
  `.env` files are included). Paths outside the repository root are rejected;
  missing optional paths are skipped with a clear `[warn]` notice.
- Runs each normalized `setup` command (string or `{name, command, timeout}`)
  with `bash -c` inside the new worktree; a non-zero exit fails cleanly with
  `KO: setup command '<name>' failed ...`.
- Reports worktree path, branch, base, copied paths, skipped paths and setup
  commands run (text summary or `--json` payload).

### `harness worktree clean` (`worktree_clean`)

```bash
harness worktree clean [--target DIR] [--root DIR] [--dry-run] \
                       [--approved] [--json]
```

| Flag | Default | Description |
| --- | --- | --- |
| `--target DIR` | `.` | Git repository whose linked worktrees are inspected. |
| `--root DIR` | *(all linked worktrees)* | Restrict cleanup to worktrees located under this root. |
| `--dry-run` | `false` | Report removable/skipped worktrees without pruning or deleting. |
| `--approved` | `false` | Required for mutation; omitting both `--approved` and `--dry-run` returns `KO`. |
| `--json` | `false` | Emit pure JSON with `removed`, `would_remove`, `skipped`, `dry_run`, `default_branch`. |

Behavior:

- Always requires `--approved` unless `--dry-run` is set (fails closed with
  `KO: explicit user approval (--approved) or --dry-run is required`).
- Inspects `git worktree list --porcelain`, skipping the main worktree, bare
  entries and the currently active worktree (`--target`).
- Identifies removable linked worktrees whose branch is already merged into the
  default branch (`development`/`main`/`master`) or whose path is missing/stale
  (`prunable`).
- Refuses any linked worktree with uncommitted changes (`git status --porcelain`
  non-empty or failing): reported in `skipped` with reason `dirty`, never
  force-deleted.
- With `--approved`: runs `git worktree remove` (no `--force`) for each clean
  merged worktree and `git worktree prune` for missing/stale records.
- `--dry-run` lists what would be removed and leaves every worktree untouched.

### Key Module Exports

- `NAME_RE`, `DEFAULT_BRANCHES`
- `worktree_create(...)`, `worktree_clean(...)` — return
  `Result = tuple[bool, dict[str, Any]]`.
- `register(subparsers)` — registers the `worktree` command group on `cli.py`.
- `main(argv=None)` — standalone CLI entry point.

## Inputs, Outputs & Exit Codes / Failure Modes

- **Human output (default)**:
  - `create` success: `OK` plus `worktree`, `branch`, `base`, `copied`,
    optional `skipped`, and `setup` lines.
  - `clean` success: `OK` plus optional `dry run: no changes made`,
    `removed: <path>`, `would remove: <path>`, `skipped: <path> (<reason>)`, or
    `no removable worktrees`.
  - Failure: `KO: <reason>`.
- **JSON output (`--json`)**:
  - Success: `{"status": "OK", ...}`.
  - Failure: `{"status": "KO", "reason": "..."}` (plus any collected worktree
    details for clean failures).
- **Exit codes**: `0` on `OK`, `1` on `KO` (or `argparse` exit `2` on invalid
  CLI syntax).
- **Fail-closed guarantees**: invalid worktree names, path traversal in
  `worktree_copy`, non-git targets, existing destinations, missing base refs,
  branch already checked out elsewhere, failing setup commands, clean without
  `--approved`/`--dry-run`, and failed worktree removal for clean candidates all
  return `KO`.

## Dependencies / Relationships

- **Called by**: `cli.py` (via `worktree.register(sub)`), users/agents via
  `harness worktree ...`, and `bin/selftest.py`.
- **Calls**: `git` (`worktree add/list/remove/prune`, `rev-parse`,
  `check-ref-format`, `merge-base`, `status`, `show-ref`), `bash -c` for `setup`
  commands, and Python stdlib `shutil`/`pathlib`/`subprocess`. Reads
  `harness.config.json` (`worktree_copy`, `setup`) from the target repository.

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness_lib/cli.py`](cli.md)
- [`bin/harness_lib/git_ops.py`](git_ops.md)
- [`bin/validate.py`](validate.md)
- [`bin/selftest.py`](selftest.md)
