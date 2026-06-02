"""Tests for the return-request builder (server-side selection validation)."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from portal.services.returns import ReturnValidationError, build_return_request
from portal.types import Article, Order


def _order(articles: list[Article], delivered_days_ago: int = 5) -> Order:
    delivery = datetime.now() - timedelta(days=delivered_days_ago)
    return Order(
        order_number="TEST-001",
        email="test@example.com",
        recipient="Test User",
        zip="12345",
        street="Test Street 1",
        city="Testville",
        order_date=delivery - timedelta(days=2),
        delivery_date=delivery,
        articles=articles,
    )


def _article(
    sku: str = "SKU-1",
    *,
    quantity: int = 1,
    quantity_returned: int = 0,
    price: float = 10.0,
    is_digital: bool = False,
    is_final_sale: bool = False,
) -> Article:
    return Article(
        sku=sku,
        name=f"Item {sku}",
        quantity=quantity,
        quantity_returned=quantity_returned,
        price=price,
        is_digital=is_digital,
        is_final_sale=is_final_sale,
        category="general",
    )


class TestBuildReturnRequest:
    def test_valid_selection_builds_request(self) -> None:
        order = _order([_article("A", quantity=2, price=10.0)])
        request = build_return_request(order, {"A": 2})
        assert request.order_number == "TEST-001"
        assert len(request.lines) == 1
        assert request.lines[0].sku == "A"
        assert request.lines[0].quantity == 2
        assert request.total_quantity == 2
        assert request.total_value == 20.0

    def test_multiple_items(self) -> None:
        order = _order([_article("A", price=5.0), _article("B", price=7.5)])
        request = build_return_request(order, {"A": 1, "B": 1})
        assert {line.sku for line in request.lines} == {"A", "B"}
        assert request.total_value == 12.5

    def test_empty_selection_is_rejected(self) -> None:
        order = _order([_article("A")])
        with pytest.raises(ReturnValidationError):
            build_return_request(order, {})

    def test_unknown_sku_is_rejected(self) -> None:
        order = _order([_article("A")])
        with pytest.raises(ReturnValidationError):
            build_return_request(order, {"GHOST": 1})

    def test_ineligible_item_is_rejected(self) -> None:
        """Server-side enforcement: a digital item can't be returned even if
        the client posts it."""
        order = _order([_article("EBOOK", is_digital=True)])
        with pytest.raises(ReturnValidationError):
            build_return_request(order, {"EBOOK": 1})

    def test_quantity_over_remaining_is_rejected(self) -> None:
        order = _order([_article("A", quantity=3, quantity_returned=1)])
        with pytest.raises(ReturnValidationError):
            build_return_request(order, {"A": 3})  # only 2 remaining

    def test_quantity_up_to_remaining_is_allowed(self) -> None:
        order = _order([_article("A", quantity=3, quantity_returned=1)])
        request = build_return_request(order, {"A": 2})
        assert request.lines[0].quantity == 2

    def test_zero_or_negative_quantity_is_rejected(self) -> None:
        order = _order([_article("A", quantity=2)])
        with pytest.raises(ReturnValidationError):
            build_return_request(order, {"A": 0})
