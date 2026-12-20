# `bin/harness_lib/preflight.py`

Source file: [`bin/harness_lib/preflight.py`](../../bin/harness_lib/preflight.py)

## Purpose

Deterministic pre-reviewer mechanical gate for an SDD feature. Runs three
itemized checks before the leader delegates work to `reviewer`: checked
`tasks.md` items, full `test-lock` verification plus changed-test coverage,
and `./init.sh --strict` in the target repository.

## Where It Runs

- **Machine-level CLI only** (registered under `harness preflight ...` via
  `cli.py`).
- **Never vendored** into target repositories.

## CLI / Entry Points & Flags

```bash
harness preflight <feature> [--target DIR] [--skip-init] [--json]
```

| Flag | Default | Description |
| --- | --- | --- |
| `<feature>` | *(required)* | Feature name matching `^[a-z0-9][a-z0-9_-]*$`. |
| `--target DIR` | `.` | Target repository to inspect and run the gate in. |
| `--skip-init` | `false` | Skip the `./init.sh --strict` check (reported as `SKIP`). |
| `--json` | `false` | Emit a pure JSON document instead of itemized text lines. |

### Checks

1. **Spec tasks checked:** for each matching `specs/<NNN>_<feature>/tasks.md`,
   fail if any line is an unchecked `- [ ] T<n>` task, listing the unchecked
   task IDs and lines. Missing `tasks.md` passes with a notice.
2. **Full `test-lock` coverage and verification:** calls
   `test_lock.verify_lock(target, feature)` and, when the target is a git
   repository, inspects paths changed per `git status --porcelain -uall`,
   `git diff --name-only HEAD`, and `git diff --cached --name-only`. Every
   changed test file (under `tests/`, `test/`, `__tests__/`; basename matching
   `test_*.py`, `*_test.py`, `*.test.*`, `*.spec.*`; or
   `specs/<NNN>_<feature>/tests.md`) must appear in the lock manifest `files`
   or `deleted`, otherwise it fails listing the uncovered file(s).
3. **`./init.sh --strict`:** executes `bash <target>/init.sh --strict` in the
   target and fails on a non-zero exit code (skipped with `--skip-init`).

### Functions

| Symbol / Function | Behavior |
| --- | --- |
| `check_tasks(target, feature)` | Returns the `tasks` check result dict (`name`, `ok`, `detail`, optional `issues`). |
| `check_test_lock(target, feature)` | Returns the `test_lock` check result dict with verification discrepancies and uncovered changed test files. |
| `check_init(target, skip_init)` | Returns the `init` check result dict from running `./init.sh --strict`. |
| `run_preflight(target, feature, skip_init=False)` | Runs all three checks and returns `{"status": "OK"|"KO", "feature", "target", "checks"}`. |
| `register(subparsers)` | Registers `harness preflight` on the main CLI parser. |

## Inputs, Outputs & Exit Codes / Failure Modes

- **Text output:** one itemized line per check (`[PASS]`, `[FAIL]`, or
  `[SKIP]`), indented issue lines, and a final `OK: preflight passed` or
  `KO: preflight failed (<n> of <total> checks)` line.
- **JSON output (`--json`):**
  `{"status": "OK"|"KO", "feature": "...", "target": "...", "checks": [...]}`;
  invalid feature names emit `{"status": "KO", "reason": "..."}`.
- **Exit codes:** `0` when every check passes (including skipped `init`);
  `1` when any check fails, the feature name is invalid, or the target is not
  a directory where expected.

## Dependencies / Relationships

- **Called by**: `cli.py` (`preflight.register`).
- **Calls**: `test_lock.verify_lock` / `lock_path`, local `git` (read-only),
  and `bash <target>/init.sh --strict`.
- **Imports**: Python stdlib only (`argparse`, `fnmatch`, `json`, `re`,
  `subprocess`, `pathlib`, `typing`).

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness_lib/cli.py`](cli.md)
- [`bin/harness_lib/test_lock.py`](test_lock.md)
- [`bin/selftest.py`](selftest.md)
