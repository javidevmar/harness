---
name: session-close
description: "Close a reviewed feature or end a work session cleanly by verifying ./init.sh, updating feature_list.json to done, writing a compact history entry, deleting transient progress and test-lock artifacts, and creating the approved atomic commit or layered commits. Use whenever closing a feature, finishing a session, cleaning up progress files, or committing reviewed changes—even if the user only says 'close this out', 'mark it done', 'wrap up the session', or 'commit the feature'."
---

# Session close

Run `harness` CLI commands from the repository root (`harness` is installed at
machine level on `PATH`, or `bin/harness` inside the harness source repo).

## Preconditions

Before modifying `feature_list.json` or `progress/`, verify:
1. Reviewer verdict is `APPROVED` (and `./init.sh --strict` is green).
2. The user has reviewed the uncommitted working tree and explicitly approved
   closing. Without explicit approval, stop and change nothing.

## Closing sequence

1. **Re-run `./init.sh`**: confirm green exit 0 (including automatic
   `test-lock verify` and all project checks).
2. **Update queue**: set the feature's `status` to `"done"` in
   `feature_list.json`.
3. **Append compact history** (3–5 lines in `progress/history.md`) so the log
   stays readable after 100+ features:
   ```markdown
   ### 2026-12-14 — #004 `user_login`
   - Shipped: email/password login with signed session cookie and TTL expiry.
   - Spec: `specs/004_user_login/` · Verified: `./init.sh --strict` (green).
   ```
4. **Delete transient artifacts**: remove `progress/spec_<name>.md`,
   `progress/tests_<name>.md`, `progress/impl_<name>.md`,
   `progress/review_<name>.md`, `progress/tests_<name>.lock.json` and
   `progress/active/<name>.md` (if present). The spec folder and history entry
   are the durable record; `validate.py` rejects orphan progress artifacts for
   `done`, `pending`, or unknown features.
5. **Reset live state & verify clean worktrees**: in single-feature mode, reset
   `progress/current.md` to its clean template and next-step line. Inspect
   `harness worktree clean --dry-run --target .` (or `git worktree list`,
   read-only) and clean finished isolated worktrees (`~/.agents/worktrees/<repo>/`
   or host-managed workspaces) with `harness worktree clean --approved --target
   .` once their branch is merged and the tree is clean. Dirty worktrees are
   refused; integrate or discard their changes first so no stale worktree
   remains in the repository.
6. **Approved commit(s) (only with explicit commit approval)**:
   ```bash
   harness git commit [--create-branch feature/<name>] --message "<conventional>" \
     (--files <paths...> | --files-from-stdin | --staged | --all-tracked) \
     --approved
   ```
   **Multi-commit layered splits are allowed** when the feature spans multiple
   architectural layers or exceeds ~15 files: split the change into N atomic
   commits grouped by layer (e.g. DB/migrations, BFF/API, UI, docs+close),
   each committed through the command above after explicit user approval.
   Keep the close commit (`feature_list.json`, history, artifact deletions)
   last; do not bundle a large multi-layer feature into one monolithic commit
   unless the user asks for it.

   **Branches:** `harness git commit ... --approved` applies equally to
   non-feature branches (`refactor/*`, `chore/*`, `fix/*`, `docs/*`, etc.).
   Never bypass it with raw `git add && git commit`, on any branch.

   Use `--create-branch` when reviewed edits sit on a base branch and need a
   new local feature branch from `HEAD` before committing. Use exactly one
   staging mode: `--files` for explicit paths, `--files-from-stdin` to read
   newline-delimited paths from stdin (no shell glob expansion), `--staged` to
   commit entries already in the index without running `git add`, or
   `--all-tracked` for tracked modifications. Always quote paths containing
   brackets or glob characters in `zsh` (e.g.
   `--files 'web/app/elecciones/[id]/page.tsx'`) or pass them via
   `--files-from-stdin`; an unquoted `[id]` triggers a `zsh` `no matches found`
   error. Require `OK` for every commit. If one returns `KO`, restore
   `feature_list.json` and the removed artifacts rather than leaving a
   half-closed state. Never push without separate explicit approval.
