# `bin/harness_lib/cli.py`

Source file: [`bin/harness_lib/cli.py`](../../bin/harness_lib/cli.py)

## Purpose

Defines the `argparse` command tree and top-level command handlers for
`harness`: `init`, `sync`, `doctor`, `test-lock`, `preflight`,
`merge-driver`, the `git` subcommand group, the `worktree` subcommand group,
and the `features` subcommand group.

## Where It Runs

- **Machine-level CLI only** (loaded by `bin/harness` from the harness source
  repository).
- **Never vendored** into target repositories.

## CLI / Entry Points & Flags

`main() -> int` builds the `harness` parser (`--version` prints
`harness <HARNESS_VERSION>`) and dispatches to the selected handler:

### `harness init` (`cmd_init`)

```bash
harness init [TARGET] [--name NAME] [--description TEXT] [--mode link|vendor] \
             [--runners RUNNERS] [--with DOCS] [--force]
```

| Flag | Default | Description |
| --- | --- | --- |
| `target` | `.` | Target repository directory (created if missing). |
| `--name` | target folder name | Project name substituted into templates. |
| `--description` | `TODO: describe this project.` | One-line project description. |
| `--mode` | `link` | `link` (symlinks + `.harness` link) or `vendor` (local copies). |
| `--runners` | *(prompt on TTY; required otherwise)* | Repeatable or comma-separated list from `t3-code`, `antigravity`, `opencode`, `generic`. |
| `--with` | `[]` | Optional project docs to copy: `data-model`, `data-sources`. |
| `--force` | `false` | Overwrite existing project-owned and shared files (never overwrites `-project.md` siblings). |

If `target` resolves to the harness source repo (`ROOT`), prints a self-hosted
message and exits `0` without changing anything.

### `harness sync` (`cmd_sync`)

```bash
harness sync [TARGET]
```

Detects whether `target` is `link`, `vendor`, or `self`, validates `runners` in
`harness.config.json`, and refreshes shared assets (`force_project=False,
force_shared=True`). In vendor mode it calls `warn_vendor_sync_git_state(target,
config)` before `warn_divergent_shared(target, runners)`, printing non-blocking
warnings for a protected branch or uncommitted changes and for locally modified
vendored shared files; both warnings still let `sync` proceed and exit `0`.

### `harness doctor` (`cmd_doctor`)

```bash
harness doctor [TARGET] [--run-checks] [--strict]
```

Runs `bin/validate.py` (if `target == ROOT`) or `<target>/.harness/bin/validate.py`
in a subprocess, always passing `--doctor-checks` and forwarding `--run-checks`
and `--strict`. `--doctor-checks` emits non-blocking `[WARN]` diagnostics for a
placeholder `.agents/checkpoints-project.md`, misplaced/orphaned/merged linked
git worktrees, and `agents.roles` option or `.agents/specs-project.md`
`thought_level` drift; with `--strict` those warnings fail the run.

### `harness test-lock` (`cmd_lock_create`, `cmd_lock_verify`)

```bash
harness test-lock create <feature> --files F [F ...] [--deleted D ...] \
                          [--reason TEXT] [--target DIR]
harness test-lock verify <feature> [--target DIR]
```

Calls `test_lock.create_lock()` or `test_lock.verify_lock()` against `--target`
(default `.`). Initial creation needs no `--reason`; recreating an existing lock
fails closed unless a non-empty `--reason "<why>"` is passed (owned exclusively
by `test-generator`), which bumps `revision` and appends to `recreations`. The
`create` help/epilog documents the exact flags and notes that `create`
overwrites the manifest in place (no `--handoff` or `--overwrite` flags;
`progress/tests_<feature>.md` and `specs/<NNN>_<feature>/tests.md` are hashed
automatically).

### `harness preflight` (`preflight.register`)

Registered by calling `preflight.register(sub)` (see
[`preflight.md`](preflight.md)). Exposes:

```bash
harness preflight <feature> [--target DIR] [--skip-init] [--json]
```

Runs the pre-reviewer checks against `--target` (default `.`): checked
`tasks.md` tasks, full `test-lock` verification plus changed-test coverage,
and `./init.sh --strict` (unless `--skip-init`). Exits `0` when all pass or
`1` when any check fails; `--json` emits a document with `status`
(`"OK"`/`"KO"`) and an itemized `checks` array.

### `harness merge-driver`

```bash
harness merge-driver feature-list <base> <ours> <theirs>
```

Registered by calling `merge_driver.register(sub)` (see
[`merge_driver.md`](merge_driver.md)). Maps git's `%O %A %B` merge-driver
placeholders to the deterministic `feature_list.json` merge and returns exit
`0` on clean merge or `1` on fail-closed conflict.

### `harness git`

Registered by calling `git_ops.register(sub)` (see [`git_ops.md`](git_ops.md)).

### `harness worktree`

Registered by calling `worktree.register(sub)` (see
[`worktree.md`](worktree.md)). Exposes:

```bash
harness worktree create <name> [--base REF] [--branch BRANCH] \
                         [--target DIR] [--root DIR] [--skip-setup] [--json]
harness worktree clean [--target DIR] [--root DIR] [--dry-run] \
                       [--approved] [--json]
```

### `harness features`

Registered by calling `feature_sources.register(sub)` (see
[`feature_sources.md`](feature_sources.md)). Exposes:

```bash
harness features pull [--target DIR] [--dry-run] [--json]
harness features push [--target DIR] [--feature NAME] [--dry-run] \
                      [--approved] [--json]
```

### Internal Helpers

- `_require_source_checkout(command)` — Ensures `TEMPLATES` exists so `init`
  and `sync` only run from a full harness source checkout.
- `_resolve_runners(values)` / `_prompt_runners()` — Parses `--runners`, prompts
  interactively on a TTY if omitted, or fails closed in non-interactive mode.
- `_invalid_runners()` — Returns a `SystemExit` describing valid runner config.

## Inputs, Outputs & Exit Codes / Failure Modes

- **Exit codes**:
  - `0` on success.
  - `1` (or `SystemExit` message, exit `1`) on invalid flags, missing
    `--runners` in non-interactive mode, non-directory target, non-harness
    target on `sync`, invalid `runners` in `harness.config.json`, missing
    validator on `doctor`, test-lock errors, or any failing `preflight` check.
  - For `doctor`, returns the exact exit code of `validate.py`.
- **Output conventions**:
  - `test-lock create`: prints `OK: <path>` or `KO: <reason>`.
  - `test-lock verify`: prints `OK: test lock is valid` or `[FAIL] <problem>`
    lines followed by `KO: <N> test lock discrepancy(ies)`.
  - `git` subcommands: handled by `git_ops._emit()` (`OK` / `KO: <reason>` or
    JSON).
  - `preflight`: prints itemized `[PASS]` / `[FAIL]` / `[SKIP]` check lines
    and a final `OK:` / `KO:` line, or a pure JSON document with `--json`.

## Dependencies / Relationships

- **Called by**: `bin/harness`.
- **Calls**: `constants.py`, `install.py`, `test_lock.py`, `preflight.py`,
  `git_ops.py`, `merge_driver.py`, `worktree.py`, `feature_sources.py`, and
  `validate.py` (via `subprocess.run` in `cmd_doctor`).

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness`](harness.md)
- [`bin/harness_lib/install.py`](install.md)
- [`bin/harness_lib/test_lock.py`](test_lock.md)
- [`bin/harness_lib/preflight.py`](preflight.md)
- [`bin/harness_lib/git_ops.py`](git_ops.md)
- [`bin/harness_lib/merge_driver.py`](merge_driver.md)
- [`bin/harness_lib/worktree.py`](worktree.md)
- [`bin/harness_lib/feature_sources.py`](feature_sources.md)
