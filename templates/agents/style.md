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

- Conventional commits, imperative mood, English: TODO if different.
- One purpose per commit.
- Body explains *why* when the subject is not enough.
- No commit without explicit user approval.

## Branches and PRs

- `feature/<name>` from the main branch.
- One feature per branch.
- Stacked features: each new branch starts from the previous feature branch and
  its PR targets that branch; only the bottom targets `main`.
- PR description: feature id/name, spec path, verification evidence, known
  limitations.
