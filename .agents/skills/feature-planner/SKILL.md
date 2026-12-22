---
name: feature-planner
description: "Turn supplied requirements into small, testable tasks with dependencies, risks and effort estimates. Use before implementing agreed functionality or revising scope."
---

# Plan from evidence

1. Read the authoritative requirements and constraints. Preserve their identifiers and distinguish mandatory outcomes from preferences. If the request has no actual requirements, return the missing inputs without inventing a backlog.
2. Trace the affected paths and dependencies, including approvals, data access, external contracts and decisions. Identify unknowns that could change the design.
3. For each requirement, describe observable acceptance criteria grounded in its wording. Label proposed interpretations for confirmation. Consider empty, invalid, boundary, unauthorized and unavailable cases where applicable.
4. Split work into independently verifiable outcomes. For each, give prerequisite tasks, affected area, expected evidence and relative complexity (small, medium or large) with the reason. Split large work further where practical.
5. Order by dependency and risk. Identify the smallest experiment to resolve each significant uncertainty, and a fallback consistent with the brief.

## Check and report

Map requirement → task → acceptance check → test level. Look for uncovered requirements, circular dependencies, hidden assumptions and features outside scope. Keep the plan in the requested format.

**Example** — Given an explicit request to reject duplicate entries, clarify what counts as a duplicate before sizing comparison logic and tests. Flag concurrent submissions if relevant.
