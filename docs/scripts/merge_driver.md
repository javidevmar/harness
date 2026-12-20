# `bin/harness_lib/merge_driver.py`

Source file: [`bin/harness_lib/merge_driver.py`](../../bin/harness_lib/merge_driver.py)

## Purpose

Deterministic git merge driver for `feature_list.json`. It merges feature
objects by `id` (sorted ascending) so parallel and stacked branch
merges/rebases do not repeatedly collide on the monolithic queue file.

## Where It Runs

- **Machine-level CLI only** (registered by `cli.py`, invoked by git through the
  local `merge.harness-feature-list.driver` config).
- **Never vendored** into target repositories.

## CLI / Entry Points & Flags

```bash
harness merge-driver feature-list <base> <ours> <theirs>
```

Arguments match git's merge driver placeholders `%O %A %B`: `<base>` is the
ancestor version, `<ours>` is the current branch version (`%A`, rewritten in
place), and `<theirs>` is the other branch version (`%B`).

Merge rules (per feature `id`):

- Present on one side only relative to base -> kept.
- Removed on one side and unchanged on the other -> removed.
- Deleted on one side and modified on the other -> fail closed.
- Modified on one side only -> take the modified version.
- Modified on both sides -> merge field by field:
  - `status` uses lifecycle precedence:
    `done` > `in_progress` > `spec_ready` > `blocked` > `pending`.
  - Any other field changed differently on both sides is a semantic conflict
    and fails closed.
- Existing fields are preserved; new fields from either side are added. The
  output keeps the object wrapper (`{"project": ..., "features": [...]}`) when
  `<ours>` is a wrapped document, or stays a bare array otherwise.

## Inputs, Outputs & Exit Codes / Failure Modes

- **Inputs**: Three UTF-8 JSON files (`%O`, `%A`, `%B`) containing feature
  arrays or wrapped `features` documents.
- **Output on clean merge**: Pretty-printed JSON (2-space indent, trailing
  newline, UTF-8) written to `<ours>`; exit `0`.
- **Fail closed (`exit 1`, stderr `KO: merge-driver feature-list: <reason>`)**:
  unreadable/invalid JSON, wrong document shape, non-object entries, missing or
  duplicate `id`, mixed id types, delete-vs-modify, unknown/conflicting status
  values, or a true same-field conflict. `<ours>` is never modified on failure,
  so git surfaces a regular conflict.
- **Constants exported**: `MERGE_DRIVER_NAME`, `GITATTRIBUTES_RULE`,
  `GIT_CONFIG_NAME_KEY`, `GIT_CONFIG_NAME_VALUE`, `GIT_CONFIG_DRIVER_KEY`,
  `GIT_CONFIG_DRIVER_VALUE`, `STATUS_PRECEDENCE`.

## Dependencies / Relationships

- **Called by**: `bin/harness` via `cli.py` (`merge_driver.register(sub)`) and
  git when `.gitattributes` maps `feature_list.json` to
  `merge=harness-feature-list`.
- **Imports**: Python 3.10+ standard library only (`argparse`, `json`, `pathlib`,
  `sys`, `typing`).
- **Installed by**: `install.py` / `files.py` (`harness init` and `harness sync`
  write the `.gitattributes` rule and configure the local git driver).

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness_lib/cli.py`](cli.md)
- [`bin/harness_lib/install.py`](install.md)
- [`bin/harness_lib/files.py`](files.md)
