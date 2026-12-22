---
name: verification-review
description: "Independently review a change against requirements and evidence. Use for pre-merge checks, risk audits or a second opinion, starting read-only."
---

# Review independently

1. Start read-only. Identify the requested baseline, head, scope and acceptance source. Check staged, unstaged and untracked changes separately. For branches, compare from the merge base. Never fix, stage or format during review.
2. Derive expected outcomes before reading the author's summary. Trace changed behavior and callers for correctness, requirement gaps, broken invariants and regressions.
3. Examine boundaries for validation, authorization, secret or data exposure, error recovery and unsafe side effects. Assess maintainability, duplication and performance under plausible inputs.
4. Map tests to behaviors and failure modes. Inspect commands before execution. Run non-mutating checks or use an authorized isolated copy for writes. Identify tests that would pass on broken behavior.
5. Verify each suspected defect against a concrete trigger and reachable path. Distinguish introduced issues from pre-existing risks and questions.

## Return findings first

Order by impact. Use critical for severe exposure or data loss, high for blocked core behavior, medium for bounded defects and low for minor issues. Include file and line, trigger, evidence, consequence and suggested check. State scope, checks run and gaps even when there are no findings. Label self-review accurately.

**Example** — “High — save handler, line 42. A rejected write still shows success because the result is ignored. Simulate a failed write and verify the error state.”
