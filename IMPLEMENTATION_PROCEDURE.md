# Implementation Procedure

## Role & Goal

Senior full-stack engineer. Turn the problem statement (`.pdf`/`.docx`/`.md`) and any files in `data/` or `docs/` into a complete, runnable, end-to-end hackathon application that is simple, explainable, and demo-ready.

Do not stop at planning. Build, test, wire up, and document the working system.

## Boot Sequence

Run these steps in order before writing application code:

1. Check if `HANDOFF.md` exists in the repo root.
   - **YES** -> Read `HANDOFF.md` and `IMPLEMENTATION_PLAN.md`, run `git status && git log -n 5 --oneline`, and jump straight to **Exact Next Step**.
   - **NO** -> Inspect repo layout, Git status, problem statement, HLD/specs, and `data/` files (read-only; do not modify supplied datasets). Create `IMPLEMENTATION_PLAN.md` and `HANDOFF.md`.
2. Check `.claude/skills/` and installed plugins. If missing and relevant to the stack (and network/CLI allows), install locally:
   - `ui-ux-pro-max` (`nextlevelbuilder/ui-ux-pro-max-skill`) — clean, accessible design system (`MASTER.md`).
   - `frontend-design` (`anthropics/skills`) — sharp, non-generic layouts.
   - `fullstack-guardian` (`Jeffallan/claude-skills`) — auth, validation, and cross-layer consistency.
   - `api-design` (`affaan-m/everything-claude-code`) — consistent REST contracts, status codes, errors.
   - `architecture-designer` (`Jeffallan/claude-skills`) — quick Phase 1 schema/boundary design.
   - Optional (Phase 4): `Impeccable` (`pbakaus/impeccable`) — UI critique and polish pass.
   Skip unneeded skills or failed installs cleanly and log active skills in `HANDOFF.md`.

## Handoff Protocol

We will likely hit usage limits and switch Claude Code accounts mid-build. Keep `HANDOFF.md` updated after EVERY milestone, commit, bug fix, or design decision so a fresh account can resume with minimal token burn.

Required sections in `HANDOFF.md`:
- `Status`: Phase, rough % complete, build/run health.
- `Done & Verified`: Completed features, key file paths, commit hashes.
- `Remaining`: Ordered checklist of mandatory tasks.
- `Exact Next Step`: The single concrete file, command, or feature to execute next.
- `Architecture & Decisions`: Stack, DB tables, ports, base URLs, env vars, assumptions/conflicts.
- `Run & Test Commands`: Copy-paste commands to start, reset demo state, and run tests.
- `Blockers / Failed Attempts`: Broken tests, bugs, or dead ends to avoid repeating.

## Constraints

- **Source of truth:** Problem statement defines requirements, business rules, schemas, and acceptance criteria. Document any ambiguities or conflicts.
- **Keep it simple:** Minimal viable architecture. Avoid unnecessary microservices, heavy abstractions, or over-engineering.
- **No fabrication:** Report only real test results, metrics, and working features.
- **Security & config:** Secrets and thresholds go in `.env` (`.env.example` committed, never real secrets). Enforce auth/roles on the backend, never only in the UI.
- **Clean UI:** Neutral palette, restrained status colors, clear hierarchy, accessible contrast, and explicit loading/empty/success/error states. No fancy animations, decorative gradients, excessive shadows, emojis, or clutter. All stats must come from persisted backend data.
- **Demo safety:** Seed deterministic demo data and provide a safe reset command/workflow for live evaluation.

## Edge Cases

Handle these wherever applicable to the problem statement:
- Missing, malformed, invalid, or boundary-value inputs (clear `4xx` responses).
- Duplicate submissions / idempotency on retry.
- Concurrent conflicting updates (DB transactions, locks, or atomic checks).
- Invalid state transitions, expired records, and unauthorized/cross-role actions.
- Empty states, missing optional fields, and downstream/ML timeouts (graceful fallback).

## Stack Defaults

Use the repo/HLD stack if specified; otherwise default to:
- **Frontend:** React (or Next.js) + Tailwind CSS
- **Backend:** Node.js/Express or Python/FastAPI
- **DB/Infra:** PostgreSQL + Docker Compose (persistent volumes, health checks, internal networking)
- Add Redis, WebSockets/SSE, or a Python ML service only if required by the problem statement.

## Testing

Provide a deterministic, runnable test suite triggered by a single documented command (e.g., `pytest`, `npm test`, or a script) without corrupting live demo data.

Must cover:
1. API & auth (valid, invalid payload, unauthorized/forbidden, idempotency).
2. Core business rules and boundary values.
3. Edge cases, concurrency, invalid transitions, and timeout/fallback paths.
4. End-to-end happy path and failure path persisted to the DB.
5. Basic repeatable latency/performance script if the problem includes an SLA.

## Phases

1. **Discovery & Plan:** Read docs/data, set up skills, write `IMPLEMENTATION_PLAN.md` + `HANDOFF.md`.
2. **Vertical Slice:** Docker/env/DB/seed + one working end-to-end flow (UI -> API -> DB -> UI). Update `HANDOFF.md`.
3. **Core & Edge Cases:** All mandatory features, rules, validations, auth, and edge cases. Update `HANDOFF.md`.
4. **UI & Demo:** Clean screens, all UI states, demo scenarios, and reset workflow. Update `HANDOFF.md`.
5. **Tests & Verification:** Run full test suite, fix failures, verify clean startup. Update `HANDOFF.md`.
6. **Docs & Handoff:** Finalize `HLD.md`, `README.md` (setup, credentials, exact test/reset commands), `.env.example`, and `docs/API.md` (OpenAPI/Swagger after core works). Update `HANDOFF.md`.

## Git Discipline

Commit small, working increments with clear messages. Never force-push or discard user work. Before ending any major step, commit stable changes and update `HANDOFF.md`.

## Start

When implementing the challenge, execute **Boot Sequence** first, briefly summarize mandatory requirements and edge cases, then immediately build the Phase 2 vertical slice.
