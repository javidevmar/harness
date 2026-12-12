# Status and roadmap

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md). Updated:
2026-12-12.

`feature_list.json` is the source of truth for the queue in target projects;
this page is a snapshot for orientation. This source repo runs
`feature_queue: false` and has no queue or bitácora.

## Done

- Portable constitution/router (`AGENTS.md`) and expanded articles
  (`.agents/specs.md`, `architecture.md`, `conventions.md`, `style.md`,
  `environment.md`).
- OpenCode agents (`leader`, `spec-author`, `test-generator`, `implementer`,
  `reviewer`, `github-handler`) and two commands (`/next-feature`,
  `/close-session`). `github-handler` is the sole git/gh mutator, runs on
  DeepSeek V4.1 Flash low reasoning and returns only `OK` or `KO: <reason>`.
- Official GitHub `gh-stack` skill shipped in `.agents/skills/gh-stack/`;
  initiative epics use one linear `gh stack` through `github-handler`.
- Feature queue, EARS spec template, bitácora (`progress/current.md` +
  `progress/history.md`) and `CHECKPOINTS.md`.
- Generic `init.sh` + `bin/validate.py`: structural validation and configurable
  setup/check runner.
- `bin/harness`: link/vendor installer, sync and doctor.
- `bin/selftest.py`: offline end-to-end check of both install modes and the SDD
  spec gate.
- JSON schemas for `feature_list.json` and `harness.config.json`.
- Project-owned templates for `AGENTS.md`, docs, progress, feature queue and
  config; optional data-model/data-sources docs.

## In progress

- No active feature. The harness source edits assets directly
  (`feature_queue: false`); test-generator integration is shipped.

## Next

1. Link the harness into the first real target repository.
2. Fill that project's `.agents/*.md` docs and `harness.config.json` checks.
3. Use the first feature to validate the flow end to end and adjust the
   templates if something is missing.

## Known risks

- **Symlink portability.** Link mode assumes macOS/Linux and a stable path to
  the harness repo. Vendor mode is the escape hatch.
- **OpenCode coupling.** Agents and commands are OpenCode-flavored. The
  constitution and specs are runner-agnostic.
- **Empty checks.** A target with `checks: []` fails `./init.sh`; add at least
  one real check. `harness doctor` still validates the structure.
- **No license yet.** The harness has no license file; add one before publishing
  it outside the local environment.
