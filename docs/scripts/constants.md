# `bin/harness_lib/constants.py`

Source file: [`bin/harness_lib/constants.py`](../../bin/harness_lib/constants.py)

## Purpose

Central source of truth for the harness CLI version, source-repository paths,
supported runner names, and the explicit file lists defining what gets
installed to target repositories (and, by exclusion, ensuring `docs/` is never
shipped to targets).

## Where It Runs

- **Machine-level CLI only** (imported by `cli.py`, `files.py`, and
  `install.py`).
- **Never vendored** into target repositories.

## Key Exports / Functions

### Constants

| Constant | Value / Meaning |
| --- | --- |
| `HARNESS_VERSION` | `"2.0.0"` — emitted by `harness --version`, rendered into templates (`{{HARNESS_VERSION}}`), and recorded in `.harness/VENDOR`. |
| `ROOT` | `Path(__file__).resolve().parents[2]` — absolute path to the harness source repository root. |
| `TEMPLATES` | `ROOT / "templates"` — directory containing project-owned templates. |
| `VALID_RUNNERS` | `("t3-code", "antigravity", "opencode", "generic")` — canonical allowed runner names. |
| `EXCLUDED_SOURCE_PATHS` | `("docs", "global-skills", "bin/harness", "bin/harness_lib", "bin/selftest.py")` — source-only and user-global prefixes mechanically rejected if ever referenced as installable shared or payload assets. |
| `PROJECT_TEMPLATES` | `(src, dst)` pairs under `templates/` rendered into target project-owned files (`AGENTS.md`, `feature_list.json`, `harness.config.json`, `.agents/{architecture,conventions,style,environment,status}.md`, `progress/{current,history}.md`). |
| `PROJECT_DOC_TEMPLATES` | `(src, dst)` pairs for `-project.md` siblings (`.agents/checkpoints-project.md`, `.agents/specs-project.md`), created once and never overwritten. |
| `SHARED_CORE` | `(src, dst)` pairs for inherited read-only assets shipped to every target regardless of runner (`init.sh`, `.agents/specs.md`, `.agents/skills/README.md`, `review-checklist`, `sdd-spec`, `tdd-handoff`, `epic-workflow`, `session-close`, `harness-sync`, and `gh-stack` with its license and references). |
| `RUNNER_SHARED` | Runner-keyed dict of inherited `(src, dst)` pairs: `t3-code` and `antigravity` add `.agents/skills/harness-orchestrator/SKILL.md`; `opencode` adds `.opencode/agents/*.md` (5 roles) and `.opencode/commands/*.md` (2 commands) from `adapters/opencode/`; `generic` adds nothing. |
| `RUNNER_TEMPLATES` | Runner-keyed dict of project templates rendered with project values: `opencode` renders `adapters/opencode/opencode.json` to `opencode.json`. |
| `OPTIONAL` | Supported `--with` doc keys: `"data-model": "data-model.md"` and `"data-sources": "data-sources.md"`. |

### Helper Functions

| Function | Parameters & Behavior |
| --- | --- |
| `is_excluded_source_path(relative)` | Returns `True` when `relative` equals or sits beneath any prefix in `EXCLUDED_SOURCE_PATHS`; enforced by `install_shared()` so excluded source files can never leak into targets. |
| `shared_pairs_for_runners(runners)` | Returns the ordered, deduplicated list of `(src, dst)` pairs combining `SHARED_CORE` and `RUNNER_SHARED` for each runner in `runners` (deduplicated by `dst`, so selecting both `t3-code` and `antigravity` lists `harness-orchestrator/SKILL.md` once). |
| `runner_templates_for_runners(runners)` | Returns the ordered, deduplicated list of `(src, dst)` project templates from `RUNNER_TEMPLATES` for the given `runners`. |

## Inputs, Outputs & Exit Codes / Failure Modes

- Pure data and helper module; performs no I/O and has no CLI entry point.
- Any path not listed in these constants (such as `docs/`, `bin/selftest.py`,
  or unselected runner adapters) is never installed into targets.

## Dependencies / Relationships

- **Imported by**: `cli.py`, `files.py`, and `install.py`.
- **Imports**: `pathlib.Path` only.

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness_lib/install.py`](install.md)
- [`bin/harness_lib/files.py`](files.md)
- [`bin/harness_lib/cli.py`](cli.md)
