# Style

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md). Naming and
conventions are in [`conventions.md`](conventions.md).

## General

- Boring over clever. The next reader is a tired human or an agent with less
  context.
- Prefer deletion over addition. Do not add an abstraction until there are at
  least two real callers.
- Follow the existing shape of the file you are editing.
- Keep lines under ~100 characters in code and Markdown tables readable.

## Python

- Python 3.10+; standard library only in the harness.
- Type hints on public functions and non-trivial internals.
- `pathlib.Path` over string path concatenation.
- `argparse` for CLIs; no third-party argument parsers.
- `subprocess.run(..., check=False)` and explicit return-code handling; never
  use `shell=True` with untrusted input.
- Docstrings for modules and public functions; comments only where the *why* is
  not obvious.
- Avoid classes when a function and a dict are enough.

## Bash

- `#!/usr/bin/env bash` and `set -u` by default. Use `set -e` only when the
  script is simple and every failure should abort.
- Quote variables: `"$var"`.
- Use functions for reusable messages.
- No `eval` of untrusted input.
- Keep `init.sh` thin; put logic in Python.

## Markdown

- ATX headings (`#`, `##`), tables for structured comparisons.
- One sentence per line is not required; keep paragraphs readable.
- Code fences with a language tag.
- Links are relative inside the repo.
- Use the term **bitácora** for `progress/current.md` + `progress/history.md`.
- Each procedure lives in one skill; link to it instead of repeating its steps
  in another doc.

## JSON

- Two-space indentation.
- No comments (JSON does not allow them).
- Stable key order: identity (`project`, `description`), rules, then data.
- Backticks are not valid JSON; use plain strings.
- `harness_version` stays an integer; `runners` and `agents.roles` are explicit.

## YAML frontmatter

- `---` delimiters at the top of the file, for adapter agents and skills.
- `name` matches the skill directory; `description` is one line and says when to
  load it, not what the skill contains.
- Adapter agent frontmatter keeps `description`, `mode` and optional
  permissions first. Keep descriptions specific: what the role does and does
  not do.

## Commits

- Git/GitHub mutations run only through `harness git ... --approved`, from
  leader context after explicit approval.
- Conventional commits, English, imperative mood; the CLI validates the subject
  mechanically.
- One purpose per commit; `commit --files` lists the exact paths.
- Body explains *why* when the subject is not enough.
- No commit without explicit user approval.
- No push without explicit user approval.

## Branches and PRs

- `feature/<name>` from the safely updated selected base via
  `harness git prepare <name> ... --approved`; see
  [epic-workflow](skills/epic-workflow/SKILL.md).
- One feature per branch.
- Stacked features: one linear `gh stack`, one layer per feature; branch from
  and target the previous unmerged feature branch, and after merge use the
  updated base. One PR per feature, no aggregate epic PR.
- PR titles use the same conventional format as commits and are validated by
  `harness git pr`.
- PR description: epic (`initiative`), ordered chain/PR links, feature id/name,
  spec path when applicable, verification evidence and known limitations.
