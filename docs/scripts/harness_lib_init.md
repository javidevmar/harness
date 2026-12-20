# `bin/harness_lib/__init__.py`

Source file: [`bin/harness_lib/__init__.py`](../../bin/harness_lib/__init__.py)

## Purpose

Package marker for `harness_lib`, the Python standard-library-only
implementation package behind `bin/harness`.

## Where It Runs

- **Machine-level CLI only** (inside the harness source repository).
- **Never vendored** into target repositories.

## Key Exports / Modules

`__init__.py` contains only the package docstring and defines no symbols. The
package is organized into ten focused modules:

| Module | Responsibility | Doc |
| --- | --- | --- |
| `cli.py` | Argument parsing and top-level command dispatch | [`cli.md`](cli.md) |
| `constants.py` | Version, paths, valid runners, and asset lists | [`constants.md`](constants.md) |
| `files.py` | Template rendering, copy/symlink, `.gitignore` and `.gitattributes` helpers | [`files.md`](files.md) |
| `install.py` | Target `init`/`sync`, mode detection, vendor hashes, local merge-driver config | [`install.md`](install.md) |
| `merge_driver.py` | Deterministic `feature_list.json` git merge driver | [`merge_driver.md`](merge_driver.md) |
| `test_lock.py` | SHA-256 test-handoff lock creation and verification | [`test_lock.md`](test_lock.md) |
| `preflight.py` | Pre-reviewer tasks, test-lock coverage, and strict init gate | [`preflight.md`](preflight.md) |
| `git_ops.py` | Deterministic, approval-gated `git` and `gh` operations | [`git_ops.md`](git_ops.md) |
| `worktree.py` | Deterministic worktree creation and approved cleanup | [`worktree.md`](worktree.md) |
| `feature_sources.py` | Pluggable external feature sources and queue sync | [`feature_sources.md`](feature_sources.md) |

## Inputs, Outputs & Exit Codes / Failure Modes

Not directly executable; imported as a package by `bin/harness`.

## Dependencies / Relationships

- **Imported by**: `bin/harness` (via `from harness_lib.cli import main`).
- **Contains**: `cli.py`, `constants.py`, `files.py`, `install.py`,
  `merge_driver.py`, `test_lock.py`, `preflight.py`, `git_ops.py`,
  `worktree.py`, `feature_sources.py`.

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness`](harness.md)
- [`bin/harness_lib/cli.py`](cli.md)
