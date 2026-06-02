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

## 2. Mapper is an anti-corruption layer, not a normalization engine

- **Decision:** Keep `mapper.py` a thin adapter that maps the demo payloads to
  our domain model, and document that multi-source normalization belongs
  elsewhere rather than building a general normalization system in the portal.
- **Rationale:** At our scale, translating each merchant/platform's payload is
  an upstream order-ingestion concern that should write one canonical order
  model; the returns portal should consume that and own only returns logic. So
  I treat the mapper as the portal's anti-corruption boundary and keep it small:
  ordered resolution chains (explicit field first, then derive from
  `product_type` / `requires_shipping` / `tags`) that cover the shapes provided.
- **Alternatives considered:** Building a source-discriminated adapter registry
  plus declarative field-mapping config now — rejected as over-engineering for
  two known shapes with no `source` field in a 4-hour task; that's the right
  design at scale but YAGNI here. Leaning on heuristic inference as the real
  strategy — rejected, it's non-deterministic; production should select a known
  adapter and fail loudly on an unknown shape instead of guessing.

## 3. Eligibility engine: ordered blocking rules, configured in YAML

- **Decision:** Each rule is a blocking predicate; rules are evaluated in the
  order declared in `portal/data/return_rules.yaml` and the **first that blocks
  wins**, returning `matched_rule` + `reason`. Config (validated by pydantic)
  owns the window length(s), which rules are enabled, their precedence, and the
  customer-facing messages; code owns what each rule means.
- **Rationale:** The brief asks for configurable (not hardcoded) results with a
  clear reason and matched rule. First-blocking-rule-wins is deterministic and
  explainable, and makes precedence explicit and reorderable. I default the
  order to intrinsic → state → time (digital, final_sale, already_returned,
  return_window) so the most specific reason surfaces. pydantic + YAML reuse the
  existing stack and fail loudly on a malformed config instead of silently
  mis-evaluating. Messages live in config because we're multi-brand.
- **Alternatives considered:** A hardcoded if/else chain — rejected, not
  configurable. A generic condition DSL / fully data-driven rule engine —
  rejected as over-engineering for four rules.
  Collecting _all_ violations per item instead of first-match — rejected, the
  customer needs one clear reason, and intrinsic-first precedence already
  surfaces the most specific one.
