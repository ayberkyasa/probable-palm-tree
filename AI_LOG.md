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
