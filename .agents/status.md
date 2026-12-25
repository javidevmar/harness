# Status and roadmap

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md). Updated:
2026-12-14.

`feature_list.json` is the source of truth for the queue in target projects;
this page is a snapshot for orientation. This source repo runs
`feature_queue: false` with `"runners": ["t3-code", "antigravity"]` and has no
queue or bitácora.

## Done

- Multi-runner harness v2.0: `t3-code`, `antigravity`, `opencode` and `generic`
  selected at install time; the core keeps zero OpenCode files and the OpenCode
  adapter lives in `adapters/opencode/`.
- Five lean roles — `leader`, `spec-author`, `test-generator`, `implementer`,
  `reviewer` — and no `github-handler`.
- Deterministic Git/GitHub CLI: `harness git
  prepare|commit|push|pr|sync-stack|sync-main ... --approved`, with mechanical
  conventional-format validation and fail-closed safety.
- Mechanical test integrity: `harness test-lock create|verify`, SHA-256
  baselines for `in_progress` features, and handoff forwarding by reference.
- Progressive-disclosure skills under `.agents/skills/`: `sdd-spec`,
  `tdd-handoff`, `epic-workflow`, `session-close`, `review-checklist`,
  `gh-stack` and `harness-orchestrator`.
- Slim `.agents/specs.md` process map; v2.0 constitution and topic docs.
- Final-state review moved from the root `CHECKPOINTS.md` into the inherited
  `review-checklist` skill, with project checkpoints in
  `.agents/checkpoints-project.md`.
- Effort lanes (`quick` / `standard` / `complex`) and safe parallelism with
  `progress/active/<name>.md`.
- Validator covers runners/roles, `## Slice`, `## Dependencies`, `tests.md`
  coverage, locks and `--check-protected-paths`; `bin/selftest.py` asserts
  behavior only.
- Feature queue, EARS spec template, bitácora, final-state `review-checklist`
  skill with project checkpoints in `.agents/checkpoints-project.md`,
  link/vendor installer, sync and doctor.

## In progress

- No active feature. The harness source edits assets directly
  (`feature_queue: false`); the v2.0 runtime layer is shipped.

## Next

1. Migrate the first real target from v1.2 following the README migration note.
2. Exercise T3 Code, Antigravity and OpenCode installs end to end on a real
   feature.
3. Fill that project's `.agents/*.md` docs and `harness.config.json` checks.
4. Adjust skills or templates if the first run exposes a gap.

## Known risks

- **v1.2 → v2.0 migration.** Project-owned `AGENTS.md` and `.agents/*.md` need
  a manual merge; stale `.opencode/`, `github-handler` and root `CHECKPOINTS.md`
  files are not deleted by sync, and a root `CHECKPOINTS-project.md` must move
  to `.agents/checkpoints-project.md`. The README documents the steps.
- **Runner drift.** Adapter files and `adapters/opencode/` can diverge; the
  self-test covers runner installs, but keep them in the same change as agent
  changes.
- **Skill duplication.** Procedures must stay in exactly one skill; repeated
  steps in the constitution or topic docs drift. Route, do not copy.
- **Symlink portability.** Link mode assumes macOS/Linux and a stable path to
  the harness repo. Vendor mode is the escape hatch.
- **Empty checks.** A target with `checks: []` fails `./init.sh`; add at least
  one real check. `harness doctor` still validates the structure.
- **No license yet.** The harness has no license file; add one before publishing
  it outside the local environment.
