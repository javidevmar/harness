# `bin/harness`

Source file: [`bin/harness`](../../bin/harness)

## Purpose

Thin executable entry point for the `harness` CLI. It prepares Python's import
path and immediately delegates all command parsing and execution to
`harness_lib.cli.main()`.

## Where It Runs

- **Machine-level CLI only** (symlinked onto `PATH`, e.g.,
  `~/.local/bin/harness -> /path/to/harness/bin/harness`).
- **Never vendored** into target repositories; `harness sync` deletes any
  legacy `.harness/bin/harness` copy.

## CLI / Entry Points & Flags

`bin/harness` exposes every subcommand registered in `harness_lib.cli`:

```bash
harness --version
harness init [TARGET] [--name NAME] [--description TEXT] [--mode link|vendor] \
             [--runners RUNNERS] [--with DOCS] [--force]
harness sync [TARGET]
harness doctor [TARGET] [--run-checks] [--strict]
harness test-lock create <feature> --files F [F ...] [--deleted D ...] [--reason TEXT] [--target DIR]
harness test-lock verify <feature> [--target DIR]
harness preflight <feature> [--target DIR] [--skip-init] [--json]
harness merge-driver feature-list <base> <ours> <theirs>
harness git <prepare|commit|push|pr|sync-stack|sync-main> ... --approved [--json]
harness git sync-main [--remote R] [--branch B] [--target DIR] --approved [--json]
# commit staging modes (exactly one): --files F... | --files-from-stdin | --staged | --all-tracked
harness worktree create <name> [--base REF] [--branch BRANCH] \
                         [--target DIR] [--root DIR] [--skip-setup] [--json]
harness worktree clean [--target DIR] [--root DIR] [--dry-run] \
                       [--approved] [--json]
harness features pull [--target DIR] [--dry-run] [--json]
harness features push [--target DIR] [--feature NAME] [--dry-run] \
                      [--approved] [--json]
```

What `bin/harness` itself does before calling `main()`:
1. Sets `sys.dont_write_bytecode = True` so running the CLI does not pollute
   `bin/` with `__pycache__/` files.
2. Prepends `str(Path(__file__).resolve().parent)` (`bin/`) to `sys.path`, so
   the script works when invoked through a symlink on `PATH` from any working
   directory.
3. Calls `sys.exit(main())`.

## Inputs, Outputs & Exit Codes / Failure Modes

- **Inputs**: Command-line arguments forwarded unchanged to `argparse` inside
  `harness_lib.cli.main()`.
- **Outputs & Exit Codes**: Returns the exact integer exit code from
  `harness_lib.cli.main()` (`0` on success, non-zero on error, refusal, or
  invalid arguments).
- **Failure modes**: Fails immediately if Python 3 is unavailable or if
  `harness_lib` is missing alongside the resolved script path.

## Dependencies / Relationships

- **Called by**: Users, agents (via `PATH`), and `bin/selftest.py`.
- **Calls**: `harness_lib.cli.main()` ([`cli.md`](cli.md)).

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness_lib/cli.py`](cli.md)
- [`bin/harness_lib/merge_driver.py`](merge_driver.md)
- [`bin/harness_lib/worktree.py`](worktree.md)
- [`bin/harness_lib/feature_sources.py`](feature_sources.md)
- [`bin/harness_lib/preflight.py`](preflight.md)
- [`bin/harness_lib/__init__.py`](harness_lib_init.md)
