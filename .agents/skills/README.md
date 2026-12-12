# Skills (optional)

The harness ships the official GitHub `gh-stack` skill (MIT) in
`.agents/skills/gh-stack/` (upstream: `github/gh-stack`). It is a shared
asset: change it in the harness source and `harness sync` updates targets.
Re-vendor from the tag recorded in its frontmatter (`metadata.github-ref`) and
keep the upstream `LICENSE`.

Put project-specific OpenCode skills in this directory (`.agents/skills/`), or
install them with your skills manager.

Useful capabilities for this workflow:

- **Spec Driven Development** — EARS, requirements, design, tasks.
- **Test Driven Development** — red, green, refactor.
- **Debugging and error recovery** — reproduce, isolate, fix, verify.
- **Git workflow and versioning** — branches, atomic commits, stacked PRs.
- **Code simplification** — delete before adding; stdlib before dependencies.
- **Context engineering** — keep the constitution and topic docs current.

A skill is not a rule. The constitution (`AGENTS.md`), the process
(`.agents/specs.md`) and the project docs are authoritative; skills are
orientation.
