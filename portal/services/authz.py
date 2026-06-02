"""Authorization helpers for the returns portal.

The lookup step verifies a customer's credentials and records the order they
proved access to in the session. Every subsequent request for order-scoped
data must confirm the session is authorized for *that specific* order — not
merely that some lookup happened. Both the server-rendered views and the REST
API funnel through :func:`session_owns_order` so the rule cannot drift between
the two surfaces.
"""

from __future__ import annotations

SESSION_ORDER_KEY = "order_number"


def session_owns_order(session_order_number: object, order_number: str) -> bool:
    """Return ``True`` only if the session proved access to ``order_number``.

    A blank session value (no prior lookup) or a mismatch against the
    requested order is denied.
    """
    return bool(session_order_number) and session_order_number == order_number
