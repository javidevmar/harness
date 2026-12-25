---
name: harness-orchestrator
description: Orchestrate the five SDD harness roles natively inside T3 Code or Antigravity using delegate_task, invoke_subagent, model-tier routing, effort lanes, safe parallelism, isolated worktrees, and the deterministic harness CLI. Use whenever acting as leader in a T3 Code or Antigravity session, starting the next feature from feature_list.json, delegating spec-author/test-generator/implementer/reviewer work, coordinating parallel features, or running stack-wide/periodic Ponytail audits—even if the user only says "next feature", "implement feature N", or "orchestrate this".
---

# Harness orchestrator (T3 Code & Antigravity)

Use this skill when acting as `leader` inside a runtime with native subagent
orchestration. `AGENTS.md` and `.agents/specs.md` stay authoritative; this skill
maps the five harness roles to native tools so you get full parallelism and
multi-model routing without OpenCode-specific files.

## Roles and model tiers

Read `agents.roles` in `harness.config.json` to route each role to the right
model tier (`reasoning` where judgment matters, `coding` where fast, accurate
code generation matters):

| Role | Default tier | Responsibility |
| --- | --- | --- |
| `leader` | `reasoning` | Decompose, gate, verify locks and coordinate; direct edits only within threshold below. |
| `spec-author` | `reasoning` | Writes `requirements.md`, `design.md`, `tasks.md` via `sdd-spec`. |
| `test-generator` | `coding` | Sole test owner: RED, contract, `tests.md`, `test-lock create` via `tdd-handoff`. |
| `implementer` | `coding` | Minimal production code to GREEN via `tdd-handoff`; never edits tests. |
| `reviewer` | `reasoning` | Read-only verdict via `review-checklist`; never edits code or tests. |

## Leader direct-edit threshold

The leader may edit files directly **only** for trivial glue/fixes touching
`<= 2` files AND `<= 30` changed lines total, and never tests or fixtures
(which remain `test-generator`-only). Any new layer, component extraction or
multi-file refactor — even outside formal SDD (ad-hoc refactors, Ponytail
cleanups, follow-up UI tweaks) — **MUST** be delegated to the configured
`coding` tier (`implementer`).

When receiving rapid user feedback (e.g., UI polish loops), batch related
tweaks and consecutive small review/UI micro-fixes into a single delegated turn
rather than cascading `delegate_task` + `task_cancel` churn or firing
back-to-back micro-delegations.

## Turn-1 worktree & branch alignment check

Before delegating **any** work, verify in turn 1 that the active thread checkout
matches the target feature's worktree: run `git branch --show-current` and
`git worktree list`. If the thread's checkout branch does not match the target
feature's worktree branch (for example, the thread was opened on root `main`
while the feature lives in `~/.agents/worktrees/<repo>/<name>`), **stop and
prompt the user** before delegating so `delegate_task(isolation: "worktree")`
branches from the correct base instead of `main`.

## Native runtime mapping

- **Antigravity inside T3 Code (ACP):** T3 Code orchestration tools
  (`delegate_task`, `orchestrator_capabilities`, `task_status`, `tool_search`,
  `tool_call`) are exposed through the `t3-code` MCP server — e.g. declared as
  `mcp_t3-code_delegate_task`, or invoked via `call_mcp_tool` targeting server
  `t3-code`, **never** as an unprefixed native tool name `delegate_task`. Check
  declared MCP tool names before fanning out parallel delegations to avoid
  parallel `unknown tool` failures.

- **Antigravity:** launch roles with `invoke_subagent`; for small corrections in
  the same feature, resume the live child via `send_message` instead of paying a
  cold start. Use `workspace: "share"` for isolated parallel worktrees.
- **T3 Code:** call `orchestrator_capabilities` once, then use `delegate_task`
  reading `agents.roles.<role>` from `harness.config.json`: pass configured
  `provider` (`target.providerInstanceId`), `model` (`target.model`) and
  `options` (`target.options`, e.g. `{"thought_level": "high"}` for Antigravity
  or `{"variant": "max"}` for OpenCode), falling back to `tier` when no exact
  model is pinned (or honoring any user-requested override). Use
  `isolation: "worktree"` for independent parallel features. Start a fresh
  `delegate_task` for new reviews; fix findings yourself only within the
  direct-edit threshold above.
- Always communicate contracts through files on disk and collect one-line
  markers (`spec_ready -> ...`, `THIS IS THE TESTS -> ...`,
  `implemented -> ...`, `APPROVED -> ...`). Never let children talk directly
  to each other; route every correction through the leader.

## Effort lanes (`effort` in `feature_list.json`)

| Effort | Flow | Human gates |
| --- | --- | --- |
| `quick` | `test-generator → implementer → reviewer` from `acceptance` (no spec). | 1 (before commit) |
| `standard` *(default)* | `spec-author → ⏸ → test-generator (slice + lock) → implementer → reviewer → ⏸ → commit`. | 2 (spec + commit) |
| `complex` | Parallel read-only exploration → `standard` + parallel multi-angle review. | 2 (spec + commit) |

Never launch `implementer` on `pending` or `spec_ready`, and never skip the
pre-commit human gate.

## Safe parallelism

- **Always safe:** parallel read-only codebase exploration before `spec-author`
  and parallel read-only multi-angle review (e.g., test/traceability reviewer +
  architecture/security reviewer).
- **Parallel features:** allowed only when `agents.max_features_in_progress > 1`,
  features do not share an `initiative`, each runs in its own isolated worktree,
  and each writes state to `progress/active/<name>.md` instead of colliding on
  `progress/current.md`. Parallel features must not share UI primitives or
  BFF/API/domain contracts (not merely different/no `initiative`); same-epic
  features stay strictly sequential.

## Stack-wide and periodic audits

Route to [review-checklist](review-checklist/SKILL.md) for the mandatory
`stack-audit` gate before merging a multi-PR stack (`<trunk>..HEAD`) and for
periodic Ponytail Ultra (`ponytail-audit`) cross-cutting cleanups. Map
`ponytail-audit` to native orchestration: 3 parallel read-only domain auditors
(Phase 1) → leader consolidated pushback/triage into disjoint file-ownership
domains (Phase 2) → parallel `coding`-tier implementers applying approved
cleanups in isolated worktrees (Phase 3) → `./init.sh --strict` and worktree
cleanup. Test changes route only through `test-generator`; do not duplicate the
checklist procedure here.
- **Worktree location & mandatory cleanup after every run:** create isolated
  worktrees with `harness worktree create <name> --target <repo>` (default
  destination `~/.agents/worktrees/<repo>/<name>`, or `$HARNESS_WORKTREES_ROOT`;
  copies `worktree_copy` files such as `.env` and runs `setup`) — never in
  sibling directories next to the repository. Clean up every worktree
  immediately once its run finishes: inspect with
  `harness worktree clean --dry-run --target <repo>` and remove clean
  merged/orphaned worktrees with `harness worktree clean --approved --target
  <repo>` (it refuses dirty worktrees; integrate or discard changes first; in
  Antigravity also `kill` finished children via `manage_subagents`, and in
  T3 Code settle/clean up finished worktree runs via host lifecycle tools).
  Check `git worktree list` before closing so no orphaned worktree is ever
  left behind in any repository.

## Multi-candidate implementer tournament (Best-of-N)

When `agents.tournament.enabled` is `true` in `harness.config.json` and the
feature's `effort` is in `agents.tournament.efforts` (default `["complex"]`,
or when the user explicitly requests parallel candidates), run **2–3** cheap
coding `implementer` candidates (e.g. DeepSeek) in parallel on the **same
locked RED contract** and let one `reviewer` (`reasoning` tier) pick the best
implementation or synthesize across winners. Keep `candidates <= 3` (never > 3;
`quick` stays `1`). Spec authoring and review stay single-pass.

**Hard tournament guard:** when `agents.tournament.enabled` is `true` and the
feature's `effort` is in `agents.tournament.efforts`, **never** silently
downgrade from the configured `candidates` (2–3) to 1 single `implementer` on
any slice or task batch without explicit user approval.

1. **Seed identical RED state into isolated worktrees:** all candidates start
   from the exact same spec + `progress/tests_<name>.md` +
   `progress/tests_<name>.lock.json`. Because uncommitted RED files are absent
   from a fresh `HEAD` worktree, propagate the RED snapshot into each candidate
   worktree before implementation (and extract only the production diff
   afterward), or use an explicitly approved `test:` checkpoint commit when the
   user prefers.
2. **Assign complementary design profiles** (from `agents.tournament.profiles`)
   so candidates explore genuinely distinct solutions instead of clones:
   - **2 candidates:** `minimal` (Ponytail / shortest diff, zero extra
     abstractions) vs `idiomatic` (cleanest architecture fit & types).
   - **3 candidates:** `minimal`, `idiomatic`, and `defensive` (explicit error
     handling, invariants, edge-case resilience).
3. **Mechanical filter first (zero wasted review tokens):** every candidate
   must pass `./init.sh --strict` (including SHA-256 `test-lock verify` and all
   project checks) and touch production files only. Disqualify any RED
   candidate or lock violation automatically before calling `reviewer`.
4. **Single-pass `reviewer` judge / synthesis:** send only the passing
   candidates' production diffs to `reviewer` (`review-checklist` multi-candidate
   comparison). It returns either:
   - `WINNER: <candidate>` — apply that candidate's production diff to the main
     working tree.
   - `SYNTHESIS: base=<candidate> + take <change> from <other>` — apply the
     base diff plus the named improvement(s), then re-verify with `reviewer`.
5. **Final gate & mandatory worktree cleanup:** run `./init.sh --strict` on the
   integrated working tree, then immediately remove and prune every candidate
   worktree via `harness worktree clean --dry-run --target <repo>` followed by
   `harness worktree clean --approved --target <repo>` (`git worktree list`
   clean) before the user pre-commit gate.

## Mechanical gate and deterministic git

- **TDD handoff and test-lock ownership**: `test-generator` alone edits tests
  and creates/recreates the lock; the leader verifies it and forwards
  `progress/tests_<feature>.md` by reference before launching `implementer`.
- **Bounded interactive checks (see `review-checklist`):** wrap interactive
  browser/server checks (`agent-browser eval`, dev-server smoke checks, etc.)
  in an explicit shell timeout and confirm every spawned dev server, browser
  daemon and background task is stopped before handing control back to the user.
- **Pre-reviewer mechanical gate:** before delegating work to `reviewer`, run
  `harness preflight <feature>` (add `--target <repo>` when not in the target
  root). It fails closed on unchecked `tasks.md` items, `test-lock` verification
  discrepancies, any changed/untracked test file missing from
  `progress/tests_<feature>.lock.json` (`files` or `deleted`), and a failing
  `./init.sh --strict` (use `--skip-init` only for isolated debugging and
  `--json` for machine-readable checks). Route failures to the owning role
  (`test-generator` or `implementer`) before starting review.
- Let `./init.sh --strict` handle mechanical verification (`test-lock verify`,
  `## Slice`, `## Dependencies`, `tests.md` coverage, protected paths and
  project checks) so reviewers focus on semantic quality.
- **Dependency analysis before implementation:** confirm `design.md`
  `## Dependencies` (or the `progress/current.md` / `active/<name>.md` record
  for `quick` / `sdd: false`) is complete before implementation starts; no
  dependency is added, replaced or removed without explicit user consent.
- Run all git/GitHub mutations through the machine-installed `harness git ... --approved`
  (`bin/harness` in the source repo) only after explicit user permission for
  that exact operation. Follow `epic-workflow` and `session-close`.
- When `harness.config.json` sets a non-`repo` `feature_source` (Obsidian
  Kanban, Notion or Jira), run `harness features pull --target <repo>` before
  selecting the next feature so `feature_list.json` reflects the external queue;
  write local statuses back with `harness features push --approved` (or
  `--dry-run` to preview) only after explicit user approval.
