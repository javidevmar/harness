# `bin/validate.py`

Source file: [`bin/validate.py`](../../bin/validate.py)

## Purpose

Standalone structural validator and executable gate for an SDD harness
repository. It verifies required files, spec folder layout, inherited-doc
integrity, `harness.config.json`, OpenCode config, protected paths, feature
queue invariants, test locks, bitácora files, and optionally runs project
`setup` and `checks`.

## Where It Runs

- **Source repository**: invoked directly by `./init.sh` or `harness doctor .`.
- **Target repositories**: vendored to `.harness/bin/validate.py` (in `vendor`
  mode) or reached through the `.harness` symlink (in `link` mode), and invoked
  by the target's `./init.sh` or `harness doctor <target>`.
- Deliberately **standalone** (stdlib only, no imports from `harness_lib`) so
  vendored targets need only this single script and `schema/*.json`.

## CLI / Entry Points & Flags

```bash
python3 bin/validate.py [ROOT] [--run-checks] [--strict] [--check-protected-paths] [--doctor-checks]
```

| Argument / Flag | Default | Description |
| --- | --- | --- |
| `ROOT` | `.` | Target repository directory to validate. |
| `--run-checks` | `false` | Runs `setup` commands before validation and `checks` after validation. Also makes an empty `checks` array a failure instead of a warning. |
| `--strict` | `false` | Turns any `[WARN]` into a failure at the end of the run. |
| `--check-protected-paths` | `false` | Runs `git status --porcelain -uall` and fails if any modified/untracked file matches `agents.protected_paths`. |
| `--doctor-checks` | `false` | Opt-in diagnostic hygiene checks (always passed by `harness doctor`; not used by `init.sh --strict`): warns on the template placeholder in `.agents/checkpoints-project.md`, linked git worktrees outside `$HARNESS_WORKTREES_ROOT/<repo>/` (default `~/.agents/worktrees`) or missing/prunable or already merged into the default branch (`development`/`main`/`master`), invalid `agents.roles.*.options.thought_level` (`low`, `medium`, `high`, `xhigh`, `minimal`) or empty/non-string `variant`, and `thought_level` drift against `.agents/specs-project.md`. |

### Key Functions

| Function | Behavior |
| --- | --- |
| `sha256_file(path)` | Streams a file in 1 MiB chunks and returns its hex SHA-256 digest. |
| `lock_path(target, feature_name, progress_dir)` | Returns `<progress_dir>/tests_<feature_name>.lock.json`. |
| `verify_lock(target, feature_name, progress_dir)` | Self-contained lock verifier checking handoff SHA-256, locked files (`MISSING`/`MODIFIED`), and deleted files (`RESURRECTED`). |
| `referenced_requirements(text)` | Collects `R<n>` references and expands ranges like `R1–R3` or `R4-R5` (up to span 100). Also imported by `bin/selftest.py`. |
| `normalize_commands(items)` | Converts string or `{name, command, required, timeout}` config entries into normalized command dicts. |
| `run_commands(root, commands, label, report)` | Executes each command via `bash -c` in `root`; respects `timeout` and `required` (`false` downgrades failure/timeout to `[WARN]`). |
| `check_required_files(root, config, report)` | Verifies core files, runner-specific files (`harness-orchestrator` for `t3-code`/`antigravity`, `.opencode/` + `opencode.json` for `opencode`), queue files (when `feature_queue` is enabled), project siblings (for installed targets), and non-empty core docs. `.agents/style.md` and `.agents/status.md` are optional project docs (installed as templates by `harness init`, not required by `validate.py`). |
| `validate_structure(root, config, report)` | Checks `specs/<NNN>_<name>` naming (`001`+), rejects nested directories, and warns on unexpected `.md` files (allows `requirements`, `design`, `tasks`, `tests`, and `*-project`). |
| `validate_shared_docs(root, report)` | In link mode, confirms symlinked read-only docs; in vendor mode, verifies every SHA-256 in `.harness/VENDOR["shared"]` and suggests moving edits to the `-project.md` sibling or running `harness sync`. |
| `validate_config(config, report, require_checks)` | Validates `project`, `harness_version >= 2`, unique valid `runners`, `checks`, `setup`, optional `worktree_copy` (non-empty relative path strings without `..`), `paths`, `agents` (`max_features_in_progress >= 1`, valid `roles`, `tier`, `model`, `provider`, string/bool `options`, and optional `tournament` with `enabled`, `candidates` in `1..3`, valid `efforts`, non-empty `profiles`), `sdd.default`, `feature_queue`, and optional `feature_source` (valid `type` and provider-required fields). |
| `validate_feature_source(feature_source, report)` | Validates `feature_source.type` (`repo`, `obsidian-kanban`, `notion`, `jira`), requires `path` for `obsidian-kanban`, `database_id` for `notion`, `base_url` for `jira`, and checks optional string/provider fields and `status_map`/`field_map` shapes. |
| `validate_opencode(root, report)` | Checks `opencode.json` is valid JSON and warns if `default_agent` is not `"leader"`. |
| `validate_feature_list(root, config, report)` | Validates queue schema, unique positive IDs and `snake_case` names, valid statuses, `max_features_in_progress`, `effort` lanes (`quick` forbids `sdd: true` and requires `acceptance`), `in_progress` test locks, and SDD spec invariants (`requirements.md` `## R<n>` + `MUST`, `design.md` `## Slice` with `entry point`/`layers`/`demo`/`enabler` and `## Dependencies` with `new dependency`/`existing dependencies`/`consent`, `tasks.md` `T<n>` + all checked at `done`, and `tests.md` covering every `R<n>`). |
| `validate_progress(root, config, report)` | Ensures `current.md` and `history.md` are non-empty, warns if `current.md` lacks `Feature in progress`, and checks `progress/active/*.md` are non-empty when `max_features_in_progress > 1`. When the feature queue is enabled and `feature_list.json` is readable, fails on orphan transient progress artifacts (`progress/{spec,tests,impl,review}_<name>.md`, `progress/tests_<name>.lock.json`, `progress/active/<name>.md`) for `done`, `pending`, or unknown features; artifacts are allowed only for `spec_ready`, `in_progress`, and `blocked` features. |
| `check_doctor_hygiene(root, config, report)` | Opt-in `--doctor-checks` warnings: placeholder `.agents/checkpoints-project.md`, linked worktrees via `git worktree list --porcelain` that are misplaced outside `<worktrees_root>/<repo_name>/`, missing/prunable, or branch-merged into the default branch, invalid/empty `agents.roles` `thought_level`/`variant` options, and `thought_level` drift versus `.agents/specs-project.md`. |
| `matches_protected(path, pattern)` / `check_protected_paths(root, config, report)` | Matches `git status` paths against `agents.protected_paths` globs (including `dir/**` prefix matching). |

## Inputs, Outputs & Exit Codes / Failure Modes

- **Inputs**: `harness.config.json`, repository filesystem state, `.harness/VENDOR`
  (vendor mode), `feature_list.json`, `specs/`, `progress/`, `git status`
  (when `--check-protected-paths` is passed), and with `--doctor-checks`:
  `.agents/checkpoints-project.md`, `.agents/specs-project.md`,
  `HARNESS_WORKTREES_ROOT` (default `~/.agents/worktrees`), and
  `git worktree list --porcelain` / `git merge-base`.
- **Output format**: Sectioned report with ANSI colors on TTYs (disabled when
  `NO_COLOR` is set) using prefixes:
  - `[OK]` — check passed
  - `[WARN]` — non-fatal warning (becomes a failure under `--strict`)
  - `[FAIL]` — fatal check failure
  Ends with `Summary` showing `[OK] harness ready (N warning(s))` or
  `[FAIL] harness not ready (M failure(s), N warning(s))`.
- **Exit codes**:
  - `0` — zero failures (and zero warnings under `--strict`).
  - `1` — missing/invalid `harness.config.json`, one or more failures, or
    warnings under `--strict`.
- **Fail-closed behavior**: Stops immediately if `harness.config.json` is
  missing or invalid JSON; fails if a vendored inherited file was edited, if a
  locked test file changed, if a required check fails or times out, if a
  transient progress artifact belongs to a `done`, `pending`, or unknown
  feature, or if `--run-checks` is used with empty `checks`.

## Dependencies / Relationships

- **Called by**: `init.sh`, `harness doctor` (`harness_lib/cli.py`), and
  `bin/selftest.py` (both as a subprocess and via `from validate import referenced_requirements`).
- **Calls**: `bash -c` (for configured `setup`/`checks`), `git status` (for
  `--check-protected-paths`), and `git worktree list` / `git merge-base` /
  `git show-ref` (for `--doctor-checks`). Uses Python stdlib only.

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness_lib/cli.py`](cli.md)
- [`bin/harness_lib/test_lock.py`](test_lock.md)
- [`bin/selftest.py`](selftest.md)
