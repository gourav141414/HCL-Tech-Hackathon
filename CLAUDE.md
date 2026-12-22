@AGENTS.md
@IMPLEMENTATION_PROCEDURE.md

# Claude Code adapter

Use `/memory` to inspect loaded guidance. Project skills under `.claude/skills/` link to the shared originals in `.agents/skills/`. Invoke a workflow by name, for example `/repo-scout`. If absent, verify that `.claude/skills/<name>` symlinks resolve to `../../.agents/skills/<name>`.

When delegation is available and authorized, give a read-only subagent a specific question, comparison base, acceptance criteria and allowed paths. For independent review, ask it to read the verification-review skill, inspect the diff from first principles and return evidence and severity without edits. Keep integration with the assigned writer. Give any additional implementing agent its own worktree and bounded ownership. Reconcile findings before handing off.
