---
name: epic-workflow
description: "Sequential initiative epic ordering, safe branch preparation, stacked PR creation, and stack synchronization via the deterministic harness git CLI. Use whenever a feature has an initiative epic, before creating or refreshing a feature branch, when opening one PR per feature or syncing a gh stack, or when reconciling successor branches after a parent PR merges—even if the user only says 'prepare the branch', 'open the PR', 'push this feature', or 'work on the next epic item'."
---

# Epic workflow and deterministic git

Run `harness` CLI commands from the repository root (`harness` is installed at
machine level on `PATH`, or `bin/harness` inside the harness source repo).

## Why git mutations are deterministic

There is no LLM `github-handler` agent. Routing branch creation, commits, pushes,
PRs and stack syncs through `harness git` eliminates flag hallucinations and
makes safety invariants (clean working tree, conventional format, protected
branches, fast-forward only, explicit approval) mechanically enforceable.

## Approval invariant

Never invoke any `harness git` command without prior explicit user permission
for that exact operation in this session. Pass `--approved` only after receiving
that permission; without it, the CLI fails closed with `KO`. Branch prep,
commit, push, PR creation, stack sync, main-branch alignment and merge are
separate approvals—one never authorizes the next.

## Epic sequencing

Features sharing an `initiative` value in `feature_list.json` form one linear
epic ordered by ascending feature `id`. Complete the predecessor's review and
user gates, green `./init.sh` and authorized commit before starting its
successor (PR merge is not required—an unmerged parent is the point of a stack).
A blocked predecessor blocks all successors; never run features of one epic in
parallel. Standalone features (no `initiative`) use an ordinary branch.

## Mandatory stack audit before merge

Before merging a multi-PR stack `<trunk>..HEAD` (for example `main..HEAD`), run
the `stack-audit` gate defined in
[review-checklist](../review-checklist/SKILL.md): Ponytail (`full`) plus
cross-layer contract verification across the combined stack, not just the
individual PRs. Fix every finding and keep `./init.sh --strict` green before
merging. The full procedure lives in `review-checklist`; route to it instead of
duplicating it here.

## Commands

```bash
harness git prepare --feature <name> [--initiative <epic>] [--remote <r>] --approved
harness git push --remote <r> [--stack] --approved
harness git pr --title "<conventional>" --body-file <path> [--base <b>] [--remote <r>] [--stack] --approved
harness git sync-stack --remote <r> --approved
harness git sync-main [--remote <r>] [--branch <b>] --approved
```

- **`prepare`**: verifies a clean tree, fetches `<remote>`, resolves the base
  (`development` preferred over `main`/`master`, disambiguated via
  `git ls-remote --symref`), checks **actual PR state** rather than git ancestry
  (catching squash/rebase merges), fast-forwards base or unmerged predecessor,
  and creates `feature/<name>` or the linear `gh stack` layer (`init`/`add`).
- **`push`**: pushes the current feature branch (`--stack` pushes the stack) and
  refuses protected branches (`main`, `master`, `development` and
  `git.protected_branches`).
- **`pr`**: validates the conventional title, opens one PR per feature (never an
  aggregate epic PR) and verifies remote `state`, `baseRefName`, `headRefName`
  and `url`. Before opening (non-stack or `--stack`), it detects local unmerged
  `feature/<parent>` branches that are ancestors of `HEAD` and fails closed
  unless each parent is `done` in its `feature_list.json` with no leftover
  `progress/` artifacts (`spec_`/`tests_`/`impl_`/`review_<parent>.md`,
  `tests_<parent>.lock.json`, `active/<parent>.md`). Without `--stack`, a trunk
  `--base` (`main`/`master`/`development`) fails while an unmerged parent exists
  (target the parent branch or use `--stack`), and targeting an unmerged parent
  `feature/<parent>` as `--base` also requires that parent to have an open PR.
  Include in the body file: epic identifier, ordered feature chain and PR links
  (unpublished marked pending), spec path, verification output and limitations.
- **`sync-stack`**: rewrites published stack branches, so run only with explicit
  user authorization for that exact action. It aborts with `KO` on conflicts or
  divergence; never auto-resolve or force-push.
- **`sync-main`**: squash-merge-aware alignment of the local base branch
  (default branch resolution unless `--branch` is passed) to its fetched remote
  tracking branch, replacing raw `git reset --hard`. Requires a clean tree and a
  single resolved remote (`--remote` if multiple). It reports `up_to_date`,
  fast-forwards (`fast_forward`), or safely resets (`squash_aligned`) only when
  every local change is already contained upstream (identical tree, all patches
  in `git cherry`, or zero-diff `git merge-tree`); genuinely unmerged local
  commits fail closed with `KO` and are left untouched.

Always read the CLI's `OK` / `KO: <reason>` output, verify repository state
read-only (`git status`, `gh pr view`) and record branch/SHA/PR evidence in the
bitácora.

## `feature_list.json` merge driver

`harness init` and `harness sync` add `feature_list.json merge=harness-feature-list`
to `.gitattributes` and, when the target is a git repository, configure the local
`merge.harness-feature-list` driver (`harness merge-driver feature-list %O %A %B`).
It merges features by ascending `id`, keeps additions/removals and single-side
edits, applies status precedence (`done` > `in_progress` > `spec_ready` >
`blocked` > `pending`), and fails closed on real same-field conflicts so git
still surfaces them. Commit `.gitattributes` with the target so the driver is
available on every branch and worktree; sync re-applies the rule and config.

## Stack details and native host tools

- Read `.agents/skills/gh-stack/SKILL.md` for non-interactive `gh stack` flags
  and exit codes (always pass `--remote`; stacks stay strictly linear).
- In T3 Code, if host native PR tools are preferred for reading or linking PRs,
  keep the exact same safety rules: never merge, force-push or rewrite history
  without explicit authorization for that exact action.
