# Decisions

## 1. Backlog order: SEC-001 first, then the backend core, then the return flow

- **Decision:** SEC-001 → BR-001 → BR-002 → FR-002 → BR-004 → FR-001, with
  BR-003 (green + extend the suite) could be done continuously via TDD. Drop the tail if
  I run out of time.
- **Rationale:** I triage by severity first, then by what unblocks the most
  work. SEC-001 is a customer-PII leak through a documented API endpoint so top
  severity, not blocked by anything, and a small fix, so it leads. BR-001/002
  are foundational: everything else reads their output, so they form the core.
  I promoted FR-002 above BR-004: a customer literally cannot complete a return
  today, so the submission flow is the core journey, whereas BR-004
  (per-category windows) is a refinement. FR-002 follows BR-002 rather than
  leading, because the submission must validate eligibility server-side.
  Building it like "everything returnable" would ship an incorrect flow.
  FR-001 (filter toggle) is the lowest-impact item and I will look at that if time left.
- **Alternatives considered:** Doing the backlog in listed order (BR-001 first)
  — rejected, it leaves a known data leak open while I build features.
