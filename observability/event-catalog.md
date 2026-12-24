# Event Catalog

| Event | Emitted by | Required fields |
|-------|------------|-----------------|
| tour.requested | TBD | TBD |
| tour.started | runner | event, timestamp, correlationId, appId, manifestVersion, stepCount, browser |
| step.completed | runner | event, timestamp, correlationId, appId, stepId, action, selectorUsed (`primary`, `fallback[n]` or empty) |
| step.selector_fallback | runner | event, timestamp, correlationId, appId, stepId, action, selectorUsed |
| step.failed | runner | event, timestamp, correlationId, appId, stepId, action, reason (never a secret or typed text) |
| tour.completed | runner | event, timestamp, correlationId, appId, manifestVersion, completed, completedWithFallback, failed |
| content.published | TBD | TBD |

Events are written one JSON object per line. Every event carries `event`, `timestamp` (UTC) and `correlationId`. Never put secrets, passwords or typed text in any field.
