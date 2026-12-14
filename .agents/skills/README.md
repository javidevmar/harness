# Skills

Skills are loaded on demand (progressive disclosure): a runtime reads only the
`name` and `description` frontmatter until a task matches, then loads the full
`SKILL.md`. They are shared assets: change them in the harness source and
`harness sync` updates targets. In a target the inherited files here are
read-only; the constitution (`AGENTS.md`), `.agents/specs.md` and the project
docs remain authoritative.

## Core skills

| Skill | Load when |
| --- | --- |
| [`sdd-spec`](sdd-spec/SKILL.md) | Authoring or amending an SDD spec. |
| [`tdd-handoff`](tdd-handoff/SKILL.md) | Tests, RED handoff, implementation to GREEN. |
| [`epic-workflow`](epic-workflow/SKILL.md) | Epics, branches or stacked PRs. |
| [`session-close`](session-close/SKILL.md) | Closing a reviewed feature or session. |
| [`review-checklist`](review-checklist/SKILL.md) | Final-state review criteria and verdict format; extends to `.agents/checkpoints-project.md`. |
| [`harness-sync`](harness-sync/SKILL.md) | Guided, zero-assumption harness sync and reconciliation using native user questions. |
| [`gh-stack`](gh-stack/SKILL.md) | Non-interactive `gh stack` (vendored, MIT). |

`gh-stack` is re-vendored from the tag recorded in its frontmatter
(`metadata.github-ref`); keep the upstream `LICENSE`.

## Optional runner skill

| Skill | Load when |
| --- | --- |
| [`harness-orchestrator`](harness-orchestrator/SKILL.md) | Native T3 Code or Antigravity. |

Project-specific skills may also live in `.agents/skills/`; `harness sync`
restores only the inherited files, and a project skill never forks one of them.
User-global skills (such as `global-skills/harness-init/`) live outside
`.agents/skills/` and are symlinked once on the user's machine — never installed
into targets.
