---
name: session-handoff
description: "Transfer an unfinished task between agents, sessions or worktrees. Use before switching writers or resuming from a previous checkpoint."
---

# Transfer ownership

## Outgoing writer

1. Stop editing. Capture `git status --short --branch`, `git rev-parse HEAD` (or unborn), `git diff --stat` and `git diff --cached --stat`. Identify untracked work, ownership and which changes predate the task.
2. Update `HANDOFF.md` in the repository root using the handoff format in `IMPLEMENTATION_PROCEDURE.md` (or return the record in chat if writing is out of scope). Record a pre-handoff snapshot and mention any subsequent handoff-only edit.
3. Describe current state, completed and incomplete work, decisions with rationale, known bugs, blockers, required environment, commands, results, skipped checks and next action. Include only safe variable names and shareable paths.
4. Identify the exact checkout and tell the recipient when writing has stopped. A commit alone cannot transport local changes. Coordinate a reviewed checkpoint or use the same directory sequentially.

## Incoming writer

1. Before implementation, independently check the worktree, branch, HEAD, staged and unstaged diffs, untracked paths and relevant files. Reconcile mismatches with the outgoing writer. Confirm ownership.
2. Re-run the smallest relevant safe check. Report stale assumptions and current evidence, then resume at the first unfinished action.

**Example** — A handoff says a test passed on a different commit. Compare the revisions and rerun that test before relying on the result.
