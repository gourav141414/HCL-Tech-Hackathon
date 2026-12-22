---
name: documentation-research
description: "Verify a changing API, configuration option or dependency behavior against authoritative sources and the version actually in use. Use when implementation depends on uncertain technical details."
---

# Resolve a technical question

1. State the exact behavior, runtime, platform and version in question. Inspect manifests, lockfiles, local help and installed package metadata where available. Distinguish requested, resolved and observed versions.
2. Start with official versioned documentation, API references, configuration schemas, release notes and migration guides. Check deprecations and breaking changes. Prefer primary source or tagged examples when documentation is ambiguous.
3. If approved and available, use Context7 to locate matching library documentation. Verify the library identity, version and claim against the original source. Keep private code, prompts, keys and data out of external queries.
4. Resolve discrepancies with a safe, isolated minimal check against the actual version. Never invent symbols or assume that the latest example works locally. If blocked, state the unresolved question and the next discriminating check.

## Check and report

Give the source link, version or date checked, relevant behavior, local evidence and limitations. Distinguish documented support from a successful runtime test.

**Example** — When an option appears in current documentation but is missing from local help, check the release that introduced it. Use the supported equivalent or propose a separately reviewed upgrade.
