---
name: repo-scout
description: "Map an unfamiliar repository or changed subsystem before planning or takeover. Use for read-only orientation and evidence-backed entry point discovery."
---

# Reconnaissance

1. Confirm the requested scope and checkout. Run `git status --short --branch` and `git ls-files`. Inspect only relevant untracked paths and top-level directories. Avoid secrets, generated trees and data dumps. Do not edit code, install packages or run setup scripts.
2. Read the README, local instructions, technical docs and decisions. Identify languages, frameworks and dependency versions from manifests, lockfiles and configuration. Distinguish declared ranges from resolved or installed versions.
3. Trace a representative path from entry point through important modules to any API, persistence or external boundary. Identify database access, migrations and ownership only where evidence exists.
4. Locate build, run, lint and test commands in task definitions and CI. Record prerequisites, fixtures and test coverage. Mark documented commands as unexecuted unless observed.

## Check and report

Cite paths and symbols for verified facts. Separate inferences, conflicting evidence and open questions. Cross-check one command against its definition. If the checkout is infrastructure-only, report the absence of application artifacts and stop. Recheck status for unintended writes.

**Example** — “Where does this command start?” Follow the declared executable to its handler and tests. If the executable is only mentioned in prose, label it unconfirmed.
