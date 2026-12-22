---
name: safe-git-workflow
description: "Manage branches, checkpoints, worktrees, integration and rollback while preserving user changes. Use before Git mutations or parallel implementation."
---

# Protect the checkout

1. Inspect `git status --short --branch`, `git worktree list`, `git diff` and `git diff --cached`. Identify ownership of untracked and staged files. Confirm the intended base and authorized operation. Pause on overlap or unknown staged content.
2. Use a unique topic branch from a verified base, and an isolated Git worktree for concurrent writers. Agree on interfaces and shared-file ownership before edits.
3. Test each logical checkpoint. With authorization, stage explicit paths or selected hunks only. Inspect `git diff --cached --check` and the full staged diff for unrelated changes, sensitive data and generated output. Commit one coherent outcome. Verify status and record its ID.
4. Before integrating, require a clean target and reviewed source. Compare from the merge base, check for conflicts and integrate only with authorization. Prefer a fast-forward when possible. If histories diverge, follow the agreed merge or PR process, coordinate conflicting hunks with owners and rerun checks.
5. For rollback, preserve evidence and explain impact first. Prefer an approved revert of a specific shared commit. For uncommitted changes, identify exact owned hunks and agree on recovery. Never reset, force-push, discard, clean, stash or overwrite work without explicit approval.

## Verify

Confirm the expected commit, branch, remaining changes and tests after each operation. Publish only with authorization.

**Example** — If another writer has staged a README, leave the index intact. Coordinate or prepare your change in an isolated worktree before committing.
