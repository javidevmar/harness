# `bin/harness_lib/git_ops.py`

Source file: [`bin/harness_lib/git_ops.py`](../../bin/harness_lib/git_ops.py)

## Purpose

Deterministic, approval-gated Git and GitHub CLI executor for the harness. It
replaces the legacy LLM `github-handler` agent: every state-changing operation
requires `--approved`, validates inputs mechanically, and fails closed on
unsafe or ambiguous repository state.

## Where It Runs

- **Machine-level CLI only** (registered under `harness git ...` via
  `cli.py`, and also runnable standalone via `python3 bin/harness_lib/git_ops.py ...`).
- **Never vendored** into target repositories.

## CLI / Entry Points & Flags

All six subcommands share these common flags:

| Common Flag | Default | Description |
| --- | --- | --- |
| `--target DIR` | `.` | Target git repository path. |
| `--approved` | `false` | Mandatory human-approval gate; omitting it always returns `KO`. |
| `--json` | `false` | Emit pure JSON (`{"status": "OK", ...}` or `{"status": "KO", "reason": "..."}`). |

### `harness git prepare` (`git_prepare`)

```bash
harness git prepare <feature> [--prefix {feature,chore,fix,docs,refactor}] \
                    [--initiative NAME] [--remote R] [--base B] \
                    [--target DIR] --approved [--json]
# also accepts --feature <feature> instead of positional <feature>
```

- Requires a clean working tree (`git status --porcelain` empty) and a valid
  `snake_case` feature name (`^[a-z0-9][a-z0-9_-]*$`).
- `--prefix` defaults to `feature` and must be one of `BRANCH_PREFIXES`
  (`feature`, `chore`, `fix`, `docs`, `refactor`); the branch is named
  `<prefix>/<feature>`.
- Auto-selects the remote if exactly one exists; fails if multiple remotes are
  configured without `--remote`. Fetches the chosen remote.
- Resolves base branch in order: `--base` if given, else `development` if
  present locally or on the remote, else unique `main`/`master` (using remote
  `HEAD` symref to disambiguate when both exist). Fast-forwards the base with
  `git merge --ff-only` and fails if diverged.
- Refuses if `<prefix>/<feature>` already exists.
- Without `--initiative`: creates `<prefix>/<feature>` from the updated base.
- With `--initiative`: requires the `gh-stack` extension. Inspects
  `gh stack view --json` and actual PR merge state (`isMerged` / `gh pr view`):
  if the latest predecessor is unmerged, refreshes it with `--ff-only` and runs
  `gh stack add <prefix>/<feature>`; otherwise initializes a new stack via
  `gh stack init <prefix>/<feature> --base <base>`.

### `harness git commit` (`git_commit`)

```bash
harness git commit --message MSG \
  (--files F [F ...] | --files-from-stdin | --staged | --all-tracked) \
  [--create-branch BRANCH] [--target DIR] --approved [--json]
```

- Validates the first line of `--message` (`-m`) against `CONVENTIONAL_RE`:
  `^(feat|fix|docs|refactor|test|chore|perf|ci|build|style)(\([a-z0-9_./-]+\))?!?: .+$`.
- Requires exactly one staging mode (fails closed with `KO: specify exactly one
  of --files, --files-from-stdin, --staged or --all-tracked` if none or more
  than one is supplied):
  - `--files F [F ...]`: stages the listed paths via `git add -- <paths...>`
    (literal argv paths, never shell-expanded globs; quote bracket paths such
    as `web/app/elecciones/[id]/page.tsx` in `zsh`).
  - `--files-from-stdin`: reads newline-delimited paths from stdin, strips
    surrounding whitespace, ignores blank lines, and fails closed if no paths
    are provided.
  - `--staged`: commits entries already in the index without running `git add`;
    fails closed if nothing is staged.
  - `--all-tracked`: stages tracked modifications via `git add -u`.
- Fails if nothing ends up staged.
- Optional `--create-branch`: validates the branch name (`git check-ref-format`),
  refuses protected branches (`main`, `master`, `development`, plus
  `git.protected_branches` from `harness.config.json`), refuses existing local
  branches, stages changes, creates/switches to the branch from `HEAD`, and
  commits there.

### `harness git push` (`git_push`)

```bash
harness git push --remote R [--stack] [--target DIR] --approved [--json]
```

- Refuses detached `HEAD` and refuses pushing any protected branch.
- Without `--stack`, queries `gh pr list --head <branch> --state all --json number,state`
  when `gh` is available: if the branch already has a `MERGED` PR and no `OPEN`
  PR, refuses to push (`KO`) and tells you to prepare a new branch from the
  updated base (offline/non-GitHub repos without `gh` fall through safely).
- Runs `git push -u <remote> <branch>` (or `gh stack push --remote <remote>`
  when `--stack` is passed). Never force-pushes.

### `harness git pr` (`git_pr`)

```bash
harness git pr --title TITLE --body-file PATH [--base B] [--remote R] \
               [--stack] [--target DIR] --approved [--json]
```

- Validates `--title` against `CONVENTIONAL_RE` and requires `--body-file` to
  exist and be non-empty. Refuses detached `HEAD`.
- Parent-branch guard (both non-stack and `--stack`): detects local
  `feature/<parent>` branches (other than the current branch) that are ancestors
  of `HEAD` but not ancestors of a local trunk branch (`development`/`main`/
  `master`) and keeps the nearest parent(s). For each unmerged parent it fails
  closed (`KO`) when:
  - `<parent>` in the parent branch's `feature_list.json` (path from
    `harness.config.json` `paths.feature_list`, default `feature_list.json`) is
    missing or its `status` is not `"done"`.
  - the parent branch tree still contains a transient `progress/` artifact
    (`paths.progress`, default `progress`): `spec_<parent>.md`,
    `tests_<parent>.md`, `impl_<parent>.md`, `review_<parent>.md`,
    `tests_<parent>.lock.json`, or `active/<parent>.md`.
  Without `--stack` and with an unmerged parent: a trunk `--base`
  (`main`/`master`/`development`) fails closed with `KO: branch contains unmerged
  commits from '<parent_branch>'; target '<parent_branch>' as --base or use
  --stack`; targeting that parent `feature/<parent>` as `--base` requires an
  open parent PR via `gh pr list --head <parent_branch> --state open --json
  number,url` (fails closed when none exists).
- Without `--stack`: requires `--base`; runs `gh pr create --base <base> --head <branch> --title <title> --body-file <path>`.
- With `--stack`: requires `--remote`; runs `gh stack submit --auto --open --remote <remote>`
  (detecting exit code `9` when stacked PRs are disabled on the repo), finds
  the current branch's PR number, and updates its title/body via `gh pr edit`.
- Verifies final PR metadata via `gh pr view --json state,baseRefName,headRefName,url,title`.

### `harness git sync-stack` (`git_sync_stack`)

```bash
harness git sync-stack --remote R [--target DIR] --approved [--json]
```

- Runs `gh stack sync --remote <remote>`. Detects exit code `3` or
  `"Sync aborted"` and fails closed without auto-resolving conflicts.

### `harness git sync-main` (`git_sync_main`)

```bash
harness git sync-main [--remote R] [--branch B] [--target DIR] --approved [--json]
```

- Requires `--approved`, a clean working tree, and a resolved remote
  (auto-selects the sole configured remote; fails on zero or multiple remotes
  without `--remote`). Fetches the chosen remote.
- Resolves `--branch` or the default base branch via `_resolve_base`; verifies
  both `refs/heads/<branch>` and `refs/remotes/<remote>/<branch>` exist.
- Returns `mode: "up_to_date"` when local `<branch>` already equals
  `<remote>/<branch>`.
- If local `<branch>` is an ancestor of `<remote>/<branch>`, fast-forwards with
  `git merge --ff-only` (checked out) or `git branch -f` (not checked out) and
  returns `mode: "fast_forward"` with `old_sha` and `new_sha`.
- If the branches diverged, verifies every local change is already contained in
  `<remote>/<branch>`: identical tree (`git diff --quiet`), no `+` lines in
  `git cherry`, or a zero-diff `git merge-tree --write-tree` whose tree equals
  `<remote>/<branch>^{tree}`. When squash-merge-safe it aligns `<branch>` via
  `git reset --hard <remote>/<branch>` (checked out) or `git branch -f` and
  returns `mode: "squash_aligned"` with `old_sha`/`new_sha`. Otherwise it fails
  closed with `KO: local branch '<branch>' has unmerged changes not present in
  '<remote>/<branch>'` without modifying `<branch>`.
- Refuses when `<branch>` is checked out in another linked worktree.

### Key Module Exports

- `CONVENTIONAL_RE`, `FEATURE_NAME_RE`, `DEFAULT_PROTECTED`, `DEFAULT_BRANCHES`,
  `BRANCH_PREFIXES` (`("feature", "chore", "fix", "docs", "refactor")`)
- `git_prepare(...)`, `git_commit(...)`, `git_push(...)`, `git_pr(...)`,
  `git_sync_stack(...)`, `git_sync_main(...)` — return
  `Result = tuple[bool, dict[str, Any]]`.
- `register(subparsers)` — registers the `git` command group on `cli.py`.
- `main(argv=None)` — standalone CLI entry point.

## Inputs, Outputs & Exit Codes / Failure Modes

- **Human output (default)**:
  - Success: `OK` followed by indented JSON payload (branch, SHAs, PR URL, etc.).
  - Failure: `KO: <reason>`.
- **JSON output (`--json`)**:
  - Success: `{"status": "OK", ...}`.
  - Failure: `{"status": "KO", "reason": "..."}`.
- **Exit codes**: `0` on `OK`, `1` on `KO` (or `argparse` exit `2` on invalid
  CLI syntax).
- **Fail-closed guarantees**: Missing `--approved`, missing `git`/`gh` binaries
  (exit `127` captured cleanly), dirty working tree, non-fast-forward base or
  predecessor divergence, multiple remotes without `--remote`, ambiguous base
  branch, invalid `--prefix`, non-conventional commit/PR title, empty staging
  area, protected branch push or creation, pushing to a branch whose PR is
  already merged, missing/empty PR body file, unmerged parent feature not
  `done` or with leftover `progress/` artifacts, trunk `--base` over an unmerged
  parent, parent `--base` without an open PR, disabled stacked PRs, stack sync
  conflicts, and unmerged diverged local changes during `sync-main` all return
  `KO` and exit `1`.

## Dependencies / Relationships

- **Called by**: `cli.py` (via `git_ops.register(sub)`), users/agents via
  `harness git ...`, and `bin/selftest.py`.
- **Calls**: `git`, `gh`, and `gh stack` via `subprocess.run(..., check=False)`.
  Reads `harness.config.json` (optional) for extra `git.protected_branches`.

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness_lib/cli.py`](cli.md)
- [`bin/selftest.py`](selftest.md)
