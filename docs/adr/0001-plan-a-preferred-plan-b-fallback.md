# 0001. Plan A preferred, Plan B fallback

## Status
Proposed

## Context
Release 1 (90 Day Pathfinder) can be delivered on the Microsoft 365 / Power Platform stack (Plan A) or as a standalone web portal in AVD with a Python API and session-local launcher (Plan B). Content, runner and contracts are needed by both.

## Decision
Plan A (Teams, Power Apps, Copilot Studio, Power Automate, Dataverse) is preferred. Plan B (standalone portal in AVD) is the fallback. Content, contracts and the runner are shared; switching plans is configuration, not rewrite.

## Consequences
- Shared code must not depend on `plans/`; provider-specific code lives in `runner/providers/` and `plans/`.
- Both plans must be kept compatible with `contracts/`.
- Plan B remains maintained enough to act as a fallback.
