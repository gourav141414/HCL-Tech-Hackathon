---
name: vertical-slice
description: "Implement one agreed user journey across the layers it actually needs, with validation, failure behavior, tests and end-to-end evidence."
---

# Deliver one observable behavior

1. Identify the actor, starting state, action, expected observable result and acceptance source. Confirm the scope and reproduce the current behavior.
2. Trace applicable UI or CLI, backend, API contract, storage, authorization and integration paths. Reuse existing boundaries. Omit layers the journey does not need.
3. Define a focused test or reproducible check. Follow data through the smallest complete implementation, including state changes and user-visible feedback. Avoid unrelated scaffolding.
4. Validate untrusted input, enforce permissions at the authoritative boundary, and handle partial failure, retries and recovery where applicable. Keep errors actionable and redacted.
5. Cover the success path, meaningful edge cases and at least the relevant failure modes. Test actual boundaries where possible and identify any doubles.

## Check and report

Run focused and affected regression tests, build and start as applicable. Exercise the journey from a known state and inspect the resulting state. Record commands, evidence and any untested live integration. Review the diff for unrelated changes.

**Example** — For a requested preference change, exercise the control, save and reload. Simulate a failed save and check that the UI does not falsely report success.
