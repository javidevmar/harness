# `bin/harness_lib/files.py`

Source file: [`bin/harness_lib/files.py`](../../bin/harness_lib/files.py)

## Purpose

Provides safe, reusable filesystem primitives for the harness installer:
template placeholder rendering, project file creation, copy/symlink operations
with overwrite guards, `.harness` symlink management, and `.gitignore` /
`.gitattributes` updates.

## Where It Runs

- **Machine-level CLI only** (imported by `install.py`).
- **Never vendored** into target repositories.

## Key Exports / Functions

| Function | Parameters & Behavior |
| --- | --- |
| `render(text, name, description, json_mode, runners=None)` | Replaces `{{PROJECT_NAME}}`, `{{PROJECT_DESCRIPTION}}`, `{{HARNESS_VERSION}}`, `{{DATE}}` (ISO `YYYY-MM-DD`), and `{{RUNNERS_JSON}}`. When `json_mode=True`, JSON-escapes `name` and `description`. |
| `rel(target)` | Returns `target` relative to `Path.cwd()` for cleaner log output, falling back to the absolute string path if outside `cwd`. |
| `write_project_template(src, dst, name, description, force, runners=None)` | Renders `src` to `dst`. Skips existing files/symlinks unless `force=True`, refuses to replace a real directory, validates JSON output when `dst.suffix == ".json"`, and prints `[create]` or `[skip]`. |
| `write_project_sibling(src, dst, name, description, runners=None)` | Creates a `-project.md` sibling only when missing (never overwrites, even under `--force`). |
| `copy_file(src, dst, force)` | Copies a shared file via `shutil.copy2`. Always replaces existing symlinks with real copies; skips existing real files unless `force=True`; refuses to replace a directory. Prints `[copy]` or `[skip]`. |
| `copy_tree(src, dst, force)` | Recursively copies all files under `src` into `dst` (sorted order) using `copy_file`. Used for `specs/_template`. |
| `make_symlink(src, dst, force)` | Creates a relative symlink `dst -> src.resolve()`. No-op if already pointing at the exact target; automatically refreshes stale symlinks; skips existing real files unless `force=True`; refuses to replace a directory. Prints `[link]` or `[skip]`. |
| `ensure_harness_symlink(target)` | Creates or refreshes `<target>/.harness` as a relative symlink to `ROOT`. Refuses to overwrite a real `.harness/` directory (directs user to `--mode vendor` or manual removal). |
| `ensure_gitignore(target, mode)` | In `link` mode, appends `.harness/` to `<target>/.gitignore` if not already present (`[write]`). In `vendor` mode, prints `[warn]` if `.gitignore` still ignores `.harness/`. |
| `ensure_gitattributes(target)` | Idempotently ensures `<target>/.gitattributes` contains `feature_list.json merge=harness-feature-list` (preserving existing content and avoiding duplicates), printing `[write]` when it appends the rule. |

## Inputs, Outputs & Exit Codes / Failure Modes

- **Outputs**: Status lines prefixed with `[create]`, `[copy]`, `[link]`,
  `[skip]`, `[write]`, or `[warn]`.
- **Fail-closed errors (`SystemExit`)**:
  - Missing template, template directory, or shared file.
  - Refusing to replace an existing directory with a file or symlink.
  - Rendered `.json` template failing `json.loads()` validation.
  - Existing real `.harness/` directory when installing in `link` mode.

## Dependencies / Relationships

- **Imported by**: `install.py`.
- **Imports**: `constants.py` (`HARNESS_VERSION`, `ROOT`), `merge_driver.py`
  (`GITATTRIBUTES_RULE`) and Python stdlib (`json`, `os`, `shutil`, `datetime`,
  `pathlib`).

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness_lib/install.py`](install.md)
- [`bin/harness_lib/constants.py`](constants.md)
- [`bin/harness_lib/merge_driver.py`](merge_driver.md)
