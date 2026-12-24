# Agentic QA Studio

Agentic QA Studio is a human-in-the-loop, agent-driven QA platform. Release 1 is the "90 Day Pathfinder" for new QA joiners: Teams chat, narrated app tours (Selenium 4 + Python in an AVD session), Agile/QA knowledge Q&A, and AI-drafted manual test cases that a human approves before they are written to Azure DevOps. Plan A (preferred) uses Teams + Power Apps + Copilot Studio + Power Automate + Dataverse. Plan B (fallback) is a standalone web portal in AVD + Python API + session-local launcher. Content, runner and contracts are shared by both plans.

## Repository map

- `.github/` - GHCP project instructions and reusable prompts.
- `docs/` - architecture notes, ADRs and runbooks.
- `governance/` - approval matrix, safety modes, AI contribution tracking, content approval policy.
- `evals/` - evaluation sets for knowledge Q&A, test case quality and KT selectors.
- `tools/` - maintainer helper scripts.
- `pipelines/` - CI/CD pipeline definitions.
- `observability/` - event catalog, logging standards, queries, alerts, dashboards.
- `contracts/` - shared schemas and OpenAPI specs.
- `api/` - shared Python API (FastAPI).
- `content-pipeline/` - validate, verify, build and publish stages for content.
- `products/` - product content; `pathfinder/` is Release 1.
- `runner/` - Selenium 4 tour runner with provider abstractions.
- `plans/` - Plan A (M365) and Plan B (standalone) implementations.

## Core principles

- Git is authoritative for manifests and narration; the catalog holds only assignments, URLs, owner, status and manifest version.
- No secrets in Git; use Key Vault references or environment variable names only.
- AI-generated content lives in `ai-generated/`; only human-reviewed PRs may move content to `verified/`. The runner and knowledge agents consume verified content only.
- Plan A/B switching is configuration, not rewrite: shared content, `contracts/` and `runner/providers/` sit between content and each plan.
- Every new feature starts with an ADR and an entry in `governance/safety-modes.md`.

## Abbreviations

| Abbreviation | Full form |
|---|---|
| ADO | Azure DevOps |
| ADR | Architecture Decision Record |
| AB# | Azure Boards work item ID (used in branch, commit and PR names) |
| AI | Artificial Intelligence |
| API | Application Programming Interface |
| AQS | Agentic QA Studio (prefix used in code and Power Platform names) |
| AVD | Azure Virtual Desktop |
| CI/CD | Continuous Integration / Continuous Delivery |
| CRED | Credential (as in `AQS_TRAINING_CRED_REF`, a reference, never a real credential) |
| GHCP | GitHub Copilot |
| HITL | Human-in-the-Loop |
| ID | Identifier (e.g. correlation ID) |
| KT | Knowledge Transfer |
| M365 | Microsoft 365 |
| OpenAPI | Open Application Programming Interface specification (formerly Swagger) |
| PR | Pull Request |
| QA | Quality Assurance |
| TBD | To Be Determined |
| URI / URL | Uniform Resource Identifier / Uniform Resource Locator |
| 30/60/90 | The first 30, 60 and 90 days plan for a new joiner |
