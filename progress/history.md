# History (append-only)

Sessions before the harness was created are in the git history.

---

## 2026-10-31 — Bootstrap of the portable harness

- **Agent:** human + AI.
- **Plan:** distill the SDD harness used in 1poller into a project-agnostic
  harness that can be linked or vendored into any repository.
- **Changes:** constitution/router (`AGENTS.md`), four OpenCode agents,
  commands, feature queue, EARS spec template, bitácora, checkpoints, executable
  validator, link/vendor installer, JSON schemas and a self-test.
- **Verification:** `./init.sh` green; the self-test installs in link and vendor
  mode and checks that the validator rejects an `sdd: true` feature without a
  spec, a done feature without impl/review artifacts, and a non-APPROVED
  verdict.
- **Close:** harness ready to link into target repositories.
