---
name: systematic-debugging
description: "Investigate a failure, regression or flaky check when the cause is uncertain. Establish a reproducible explanation before changing behavior."
---

# Diagnose before editing

1. Reproduce with the smallest safe input. Capture the command, revision, environment, expected and actual result, and frequency for intermittency.
2. Inspect redacted logs, traces, recent diffs and relevant tests. Find the first divergence from the working path. If blocked, report the missing evidence and a safe next probe.
3. Rank plausible hypotheses. For each, predict a distinct observable result and vary one factor at a time. Prefer read-only probes and isolated fixtures.
4. Confirm the root cause by a controlled comparison or failing regression test. Explain the causal chain. If evidence contradicts the theory, revise it before editing.
5. Apply the smallest fix at the responsible boundary. Avoid speculative changes, unrelated cleanup and suppressing the symptom.
6. Rerun the original reproduction, a regression check and nearby tests. Repeat intermittent cases under comparable conditions.
7. Document the trigger, root cause, fix, commands, outcomes and remaining uncertainty.

## Verification example

For a failure only under paths with spaces, run the same fixture in two names. Confirm the argument split before changing quoting. Verify both names after the fix and retain the failing case as a regression check.
