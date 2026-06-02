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

## 4. Return submission flow validates server-side (FR-002)

- **Decision:** Build the flow as articles → confirm → submit → success using
  Post/Redirect/Get. A small, purpose-built `ReturnRequest`/`ReturnLine` lives
  in `types.py`; a `services/returns.py` builder re-evaluates eligibility and
  re-checks quantities on **both** the confirm and submit steps. Every step is
  gated by the SEC-001 `session_owns_order` check. The success summary is passed
  via the session and shown once.
- **Rationale:** The client is untrusted — the page's "selectable" flags are
  only a hint — so the server re-validates the selection against the eligibility
  engine each time; a tampered or stale POST cannot register a return for an
  ineligible item or more units than remain. Re-checking at submit (not just
  confirm) is defense in depth. PRG avoids duplicate submissions on refresh.
- **No persistence — a deliberate scope choice, not an oversight.** The scaffold
  models the data layer as a read-only JSON fixture (`orders_raw.json`); the
  SQLite DB exists only for Django sessions, and no backlog item asks for
  storage. So "complete a return end-to-end" means the customer journey, not a
  database write: I generate a confirmation id and show success without mutating
  the fixture. In production the obvious next step is an ORM model for submitted
  returns plus updating `quantity_returned`; I left that out on purpose to spend
  a 4-hour budget on the logic/security/UX the challenge is actually testing, and
  to avoid an inconsistent two-store model (orders in JSON, returns in SQLite).
- **Alternatives considered:** Trusting the posted selection — rejected on
  security/correctness grounds. Adding ORM models/migrations to persist returns — rejected as
  out-of-scope over-engineering for this exercise (see above).

## 5. Code hygiene found while auditing the scaffold (OPEN-001)

- **Decision:** Remove cruft left in the scaffold and leave the codebase a
  little cleaner than I found it: (1) delete the orphaned `portal/models.py`
  (referenced nowhere, false "is used by…" docstring, duplicates `types.py`,
  misleading filename for non-ORM dataclasses); (2) drop the hand-built
  `_serialize_*` methods in `api.py` that mirrored the DRF serializers, letting
  the serializers serialize domain objects directly (single source of truth for
  the response shape).
- **Rationale:** Both were pre-existing, not introduced by my changes; they are
  exactly the "previous engineer left it rough" kind of thing OPEN-001 invites.
  Each is small, scoped, and improves clarity without changing behavior.
- **Known follow-up (out of time):** the derived fields `remaining_qty` /
  `selectable` / `quantity_options` are computed in two places — `views.py`
  (`_article_rows`) and `api.py` (`EligibilityEntrySerializer`). The clean fix is
  `remaining_quantity` / `is_selectable` as computed properties on
  `ArticleEligibility` that both layers read. I ran out of the 4-hour budget to
  implement and test it properly, so I'm documenting it rather than shipping a
  rushed, under-tested change. It's low-risk and isolated.

## 6. Skip FR-001 (out of time)

- **Status:** Not implemented. I hit the 4-hour limit. Per the ground rules I
  stopped and submitted rather than rush it.
- **Why this one:** It's the lowest-impact item so it was the planned drop-off (see decision 1).
- **Scope if resumed:** an HTMX toggle that re-renders the article list filtered
  on the `selectable` flag the eligibility engine already produces — a small
  template partial plus a view branch, with no backend or rules changes needed.
