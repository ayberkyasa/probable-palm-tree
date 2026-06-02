"""Build and validate a customer's return request.

The articles page is only a hint about what *looks* selectable; the source of
truth is the server. ``build_return_request`` re-evaluates eligibility and
re-checks quantities, so a tampered or stale POST can never register a return
for an ineligible item or more units than remain. Views call this before
showing the confirmation page and again before submitting.
"""

from __future__ import annotations

from datetime import datetime

from portal.services.eligibility import RulesConfig, evaluate_eligibility
from portal.types import Order, ReturnLine, ReturnRequest


class ReturnValidationError(Exception):
    """Raised when a requested return selection is not valid."""


def build_return_request(
    order: Order,
    selections: dict[str, int],
    *,
    now: datetime | None = None,
    config: RulesConfig | None = None,
) -> ReturnRequest:
    """Validate *selections* (sku -> quantity) against *order* and build a request.

    Raises:
        ReturnValidationError: if nothing is selected, an sku is unknown or
            ineligible, or a quantity is out of the allowed range.
    """
    results = evaluate_eligibility(order, now=now, config=config)
    by_sku = {result.article.sku: result for result in results}

    lines: list[ReturnLine] = []
    for sku, quantity in selections.items():
        result = by_sku.get(sku)
        if result is None:
            raise ReturnValidationError(f"Unknown item: {sku}.")

        article = result.article
        if not result.returnable:
            raise ReturnValidationError(
                f"{article.name} is not eligible for return."
            )

        remaining = max(article.quantity - article.quantity_returned, 0)
        if quantity < 1:
            raise ReturnValidationError(
                f"Quantity for {article.name} must be at least 1."
            )
        if quantity > remaining:
            raise ReturnValidationError(
                f"Cannot return {quantity} of {article.name}; "
                f"only {remaining} remaining."
            )

        lines.append(
            ReturnLine(
                sku=article.sku,
                name=article.name,
                quantity=quantity,
                price=article.price,
            )
        )

    if not lines:
        raise ReturnValidationError("Select at least one item to return.")

    return ReturnRequest(order_number=order.order_number, lines=lines)
