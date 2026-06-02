# AI Log

## SEC-001 — IDOR on the returns API

- **Tool:** Claude Code
- **Prompt summary:** Audit the codebase and locate the vulnerability; follow a
  TDD flow (check for existing coverage, write a failing exploit test, run to see red, fix,
  re-run to see green). I drove prioritization (security first) and the fix design (shared
  ownership check across both DRF View and Django View for consistency); the AI explored the code and drafted
  the test + fix.
- **How you verified the output:** Confirmed no existing test covered
  cross-order access; exploit test failed before fixing (200 instead of 403) and
  passed after fixing; `ruff` and `mypy` are also okay.

## BR-001 — Mapper / payload normalization

- **Tool:** Claude Code
- **Prompt summary:** Implement the missing `is_digital` / `is_final_sale` /
  `category` mapping across the two payload shapes (follow TDD again).
  Read DECISIONS.md #2 for the ADR behind this ticket. Update TestMapArticleMissingFields class
  by adding asserts for each article (separate into methods by each article).
  Write a new test class for different articles including more edge cases.
- **How you verified the output:** Mapper test suite green; `ruff` and `mypy` clean.

## BR-002 — Eligibility engine

- **Tool:** Claude Code
- **Prompt summary:** Build the configurable eligibility engine (TDD against the
  failing tests). Look at the `return_rules.yaml` for structure. Read DECISIONS.md #3 for how to implement.
  Don't forget adding new unit tests which is not covered by existing ones
  like overriding rule config and strict return window.
- **How you verified the output:** Eligibility test suite green; `mypy` and `ruff` clean.

## FR-002 — Return submission flow

- **Tool:** Claude Code
- **Prompt summary:** Build the missing flow (articles → confirm → submit →
  success) with TDD. See DECISIONS.md #4.
- **How you verified the output:** Full flow covered by integration tests
  (incl. server-side rejection of an ineligible item at confirm and submit, and
  cross-order access blocked); full suite green; `ruff` and `mypy` clean.
