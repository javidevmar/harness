# Style — {{PROJECT_NAME}}

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md). Naming and
conventions are in [`conventions.md`](conventions.md).

Fill this file before the first feature. Prefer the existing shape of the code
over a new style guide.

## General

- Boring over clever; deletion over addition.
- Follow the formatter and linter already configured in the project.
- Keep functions small and names explicit.

## Language-specific

### TODO: language / runtime

- Formatter: TODO.
- Linter: TODO.
- Type checking: TODO.
- Test convention: TODO.

## Comments and documentation

- Comments explain *why*, not *what*.
- Docstrings/public docs: TODO language and level of detail.

## Commits

- Git/GitHub mutations are executed only by `github-handler`, from leader
  context after explicit approval.
- Conventional commits, imperative mood, English: TODO if different.
- One purpose per commit.
- Body explains *why* when the subject is not enough.
- No commit without explicit user approval.

## Branches and PRs

- `feature/<name>` from the safely updated selected base; see
  [epics and stacked PRs](../.agents/specs.md#epics-and-stacked-prs).
- One feature per branch.
- Stacked features: one linear `gh stack`, one layer per feature; branch from
  and target the previous unmerged feature branch, and after merge use the
  updated base. One PR per feature, no aggregate epic PR.
- PR description: epic (`initiative`), ordered chain/PR links, feature id/name,
  spec path when applicable, verification evidence and known limitations.
