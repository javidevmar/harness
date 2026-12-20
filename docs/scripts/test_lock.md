# `bin/harness_lib/test_lock.py`

Source file: [`bin/harness_lib/test_lock.py`](../../bin/harness_lib/test_lock.py)

## Purpose

Creates and verifies immutable SHA-256 test-handoff lock files
(`progress/tests_<feature>.lock.json`) so the leader and `./init.sh` can prove
that tests, test specs, and the handoff contract were not altered during
implementation.

## Where It Runs

- **Machine-level CLI only** (invoked via `harness test-lock create|verify`
  from `cli.py`).
- Note: `bin/validate.py` carries its own standalone copy of `verify_lock()` so
  vendored targets can verify locks during `./init.sh` without importing
  `harness_lib`.

## Key Exports / Functions

| Symbol / Function | Parameters & Behavior |
| --- | --- |
| `LOCK_VERSION` | `1` — schema version written to the lock JSON. |
| `FEATURE_NAME_RE` | `^[a-z0-9][a-z0-9_-]*$` — valid feature name pattern. |
| `SPEC_DIR_RE` | `^\d{3}_[a-z0-9][a-z0-9_-]*$` — valid spec folder pattern. |
| `sha256_file(path)` | Streams a file in 1 MiB chunks and returns its hex SHA-256 digest. |
| `lock_path(target, feature_name, progress_dir=None)` | Validates `feature_name`, resolves `progress_dir` (honoring `paths.progress` in `harness.config.json`, defaulting to `progress`), and returns `<progress_dir>/tests_<feature_name>.lock.json`. |
| `create_lock(target, feature_name, files, deleted=None, reason=None)` | Validates `feature_name`, normalizes all paths relative to `target` (rejecting any path that escapes `target`), automatically includes `specs/<NNN>_<feature>/tests.md` if present, hashes `progress/tests_<feature>.md` if present, hashes every file in `files`, and writes the lock JSON. Initial creation writes `revision: 1` and `recreations: []`; when the lock already exists, a non-empty `reason` is required, `revision` increments, and `{"revision": <n>, "reason": <reason>}` is appended to `recreations` (prior entries preserved). Returns the lock `Path`. |
| `verify_lock(target, feature_name)` | Reads the lock JSON and verifies the handoff file, every locked file, and every deleted file. Returns a `list[str]` of discrepancies (empty list means valid). |

### Lock File Schema (`progress/tests_<feature>.lock.json`)

```json
{
  "version": 1,
  "feature": "user_login",
  "revision": 2,
  "recreations": [
    {
      "revision": 2,
      "reason": "fix flaky fixture"
    }
  ],
  "handoff_path": "progress/tests_user_login.md",
  "handoff_sha256": "<hex-sha256 or null>",
  "files": {
    "specs/004_user_login/tests.md": "<hex-sha256>",
    "tests/test_login.py": "<hex-sha256>"
  },
  "deleted": [
    "tests/test_legacy_login.py"
  ]
}
```

## Inputs, Outputs & Exit Codes / Failure Modes

- **When creating (`create_lock`)** raises `ValueError` (converted by `cli.py`
  to `KO: <reason>` and exit code `1`) if:
  - `feature_name` does not match `^[a-z0-9][a-z0-9_-]*$`.
  - The lock file already exists and `--reason` is missing or blank; the error
    states that only `test-generator` may recreate a lock, that a non-empty
    `--reason "<why>"` is required, that `create` overwrites the manifest
    automatically, and that there are no `--overwrite`/`--handoff` flags (the
    handoff `progress/tests_<feature>.md` and spec
    `specs/<NNN>_<feature>/tests.md` are hashed automatically).
  - An existing lock file is unreadable JSON.
  - Any path in `files` or `deleted` escapes `target` (e.g., `../outside.py`).
  - Any file in `files` does not exist or is not a regular file.
- **When verifying (`verify_lock`)** returns discrepancy strings (non-empty
  list causes `cli.py` to print `[FAIL] ...` + `KO: ...` and exit `1`):
  - `lock file not found: ...` / `lock file is unreadable: ...` / `lock file is not a JSON object`
  - `INVALID: handoff_sha256 without handoff_path`
  - `MISSING: <path> (handoff)` / `MODIFIED: <path> (handoff)`
  - `INVALID: files entry must map path to sha256`
  - `MISSING: <path>` / `MODIFIED: <path>`
  - `RESURRECTED: <path>` (a path recorded in `deleted` exists again)

## Dependencies / Relationships

- **Called by**: `cli.py` (`cmd_lock_create`, `cmd_lock_verify`).
- **Mirrored by**: `bin/validate.py` (`verify_lock`, which runs automatically
  for every `in_progress` feature that has a lock file).
- **Imports**: Python stdlib only (`hashlib`, `json`, `re`, `pathlib`,
  `typing`).

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness_lib/cli.py`](cli.md)
- [`bin/validate.py`](validate.md)
- [`bin/selftest.py`](selftest.md)
