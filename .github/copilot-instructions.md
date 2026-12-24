# Project context
Agentic QA Studio - human-in-the-loop QA platform. Release 1: 90 Day Pathfinder. AI is used only through Copilot Studio / Power Automate (Plan A) or an approved AI service (Plan B). The Python runner never calls any AI model.

# Rules
- Runner executes data-driven steps from a verified kt-manifest only. Never exec/eval generated code.
- Use Selenium 4 with primary and fallback selectors. If a step fails, narrate the fallback message and log the step; do not crash the tour.
- Highlight elements with an injected overlay element, not by editing the app's own elements.
- Never hardcode, print or log credentials. Credentials come from the configured secrets provider; flows and API pass references only.
- Write AI drafts only into `ai-generated/` folders. Never write into `verified/`.
- Provider-specific code lives only in `runner/providers/` and `plans/`. Shared code must not import from `plans/`.
- Every API, flow and runner event carries a correlation ID and uses the event names in `observability/event-catalog.md`.
- Flows called by Copilot Studio must respond within 100 seconds: queue the work and return immediately.
- Python: 3.12 minimum (runner host runs 3.14; do not use features newer than 3.12), type hints, ruff, pytest. API: FastAPI + Pydantic v2. Connector specs must stay OpenAPI 2.0 and under 1 MB.

# Naming
- Branches: feature/AB<id>-<desc>, fix/AB<id>-<desc>. Commits and PRs start with AB#<id>.
- Manifests: kt-manifest.<appId>.json (appId lowercase, no spaces). Narration: narration/<appId>/step-<nn>.md
- Power Platform: solution "Agentic QA Studio", prefix "aqs", agents AQS-Agent-<Purpose>, flows AQS-Flow-<Module>-<Action>, connection references AQS-Conn-<Service>, env variables aqs_<Name>, tables aqs_<entity>.
