# CHECKPOINTS — final state evaluation

Use this before declaring a feature `done`. `./init.sh` is the executable gate;
this file is the human/agent checklist. A checked box means the condition is
true for the current working tree, not that it was true at some point.

## C1 — The harness is complete

- [ ] `AGENTS.md`, `CHECKPOINTS.md`, `feature_list.json`,
      `harness.config.json`, `init.sh`, `progress/current.md`,
      `progress/history.md` and `.agents/specs.md` exist.
- [ ] The four agents exist in `.opencode/agents/`: `leader`, `spec-author`,
      `implementer`, `reviewer`.
- [ ] The two commands exist in `.opencode/commands/`: `next-feature`,
      `close-session`.
- [ ] `./init.sh` exits with code 0.

## C2 — State is coherent

- [ ] At most `agents.max_features_in_progress` features are `in_progress`
      (default: 1).
- [ ] Every `done` feature has green checks.
- [ ] Every feature id and name is unique; every status is valid.
- [ ] `progress/current.md` is empty or describes only the active session (no
      leftovers from previous sessions).
- [ ] `progress/history.md` has one entry per closed session.

## C3 — The code respects the repo rules

- [ ] Layers and boundaries follow `.agents/architecture.md`.
- [ ] Naming, logging, errors and security follow `.agents/conventions.md`.
- [ ] Formatting and language conventions follow `.agents/style.md`.
- [ ] No new dependency without explicit user consent.
- [ ] No secrets in code, logs, docs or fixtures.
- [ ] No debug prints, temporary files or context-free TODOs.
- [ ] If the project has a schema or generated artifacts, every source of truth
      is updated together (for example ERD ↔ models ↔ migration).
- [ ] Documentation affected by the change is updated in the same change.

## C4 — Verification is real

- [ ] `./init.sh` is green, including every `required: true` check in
      `harness.config.json`.
- [ ] At least one real project check is configured.
- [ ] The feature has tests (or a documented manual verification where a test
      cannot reach the behavior).
- [ ] No unexplained skipped tests.
- [ ] CI is green for the working branch, if CI exists.
- [ ] Manual checks are reproducible and documented in
      `progress/impl_<name>.md`.

## C5 — The session closed well

- [ ] No temporary files, caches or untracked junk outside `.gitignore`.
- [ ] `progress/history.md` has an entry for the session.
- [ ] `feature_list.json` reflects the real state.
- [ ] Commits are atomic, conventional and made only with explicit user
      approval.
- [ ] The branch is correct; no push happened without explicit user approval.
- [ ] The working tree contains only the intended changes.

## C6 — Spec Driven Development

- [ ] Every `sdd: true` feature in `spec_ready`, `in_progress` or `done` has
      `specs/<NNN>_<name>/requirements.md`, `design.md` and `tasks.md`.
- [ ] `requirements.md` uses strict EARS (see `.agents/specs.md`) and every
      acceptance criterion from `feature_list.json` maps to at least one
      `R<n>`.
- [ ] Every `R<n>` has at least one concrete test or an approved, documented
      verification method.
- [ ] Every task in `tasks.md` is `[x]` for a `done` feature. If a task cannot
      be completed, amend the spec and get reviewer approval; do not leave an
      unchecked box.
- [ ] `progress/impl_<name>.md` contains the `R<n> → test` map.
- [ ] `progress/review_<name>.md` exists and the reviewer verdict is
      `APPROVED`.

## Project-specific checkpoints

Add project-specific conditions here or in `.agents/conventions.md`. Keep them
objective and executable where possible. The generic boxes above are the floor,
not the ceiling.
