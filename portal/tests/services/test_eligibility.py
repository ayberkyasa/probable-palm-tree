"""Tests for the eligibility engine.

This is a starting point — not exhaustive.  You are expected to add tests
that cover your rules and edge cases.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TypedDict, Unpack

from portal.services.eligibility import (
    ReturnWindow,
    RuleId,
    RulesConfig,
    RuleSpec,
    evaluate_eligibility,
)
from portal.types import Article, Order


def _config(
    *rules: tuple[RuleId, str],
    default_days: int = 30,
    by_category: dict[str, int] | None = None
) -> RulesConfig:
    """Build an in-memory rules config for tests (bypasses the YAML file)."""
    return RulesConfig(
        return_window=ReturnWindow(
            default_days=default_days,
            by_category=by_category or {},
        ),
        rules=tuple(RuleSpec(id=rule_id, reason=reason) for rule_id, reason in rules),
    )


class _ArticleData(TypedDict):
    sku: str
    name: str
    quantity: int
    quantity_returned: int
    price: float
    is_digital: bool
    is_final_sale: bool
    category: str


class _ArticleOverrides(TypedDict, total=False):
    sku: str
    name: str
    quantity: int
    quantity_returned: int
    price: float
    is_digital: bool
    is_final_sale: bool
    category: str


def _make_order(
    articles: list[Article],
    delivery_date: datetime | None = None,
) -> Order:
    return Order(
        order_number="TEST-001",
        email="test@example.com",
        recipient="Test User",
        zip="12345",
        street="Test Street 1",
        city="Testville",
        order_date=datetime(2025, 12, 1, 10, 0),
        delivery_date=delivery_date or datetime(2025, 12, 5, 14, 0),
        articles=articles,
    )


def _make_article(**overrides: Unpack[_ArticleOverrides]) -> Article:
    defaults: _ArticleData = {
        "sku": "TEST-SKU",
        "name": "Test Article",
        "quantity": 1,
        "quantity_returned": 0,
        "price": 19.99,
        "is_digital": False,
        "is_final_sale": False,
        "category": "general",
    }
    defaults.update(overrides)
    return Article(**defaults)


class TestDigitalItems:
    """Digital items should not be returnable."""

    def test_digital_item_is_not_returnable(self) -> None:
        order = _make_order(
            articles=[
                _make_article(sku="EBOOK-01", name="E-Book", is_digital=True),
            ]
        )
        results = evaluate_eligibility(order)
        assert results[0].returnable is False
        assert results[0].matched_rule == "digital"
        assert results[0].reason != ""


class TestFinalSale:
    """Final-sale items should not be returnable."""

    def test_final_sale_item_is_not_returnable(self) -> None:
        order = _make_order(
            delivery_date=datetime.now() - timedelta(days=5),
            articles=[_make_article(is_final_sale=True)],
        )
        result = evaluate_eligibility(order)[0]
        assert result.returnable is False
        assert result.matched_rule == "final_sale"
        assert result.reason != ""


class TestAlreadyReturned:
    """Fully returned items should not be returnable."""

    def test_fully_returned_is_not_returnable(self) -> None:
        order = _make_order(
            articles=[
                _make_article(quantity=1, quantity_returned=1),
            ]
        )
        results = evaluate_eligibility(order)
        assert results[0].returnable is False
        assert results[0].matched_rule == "already_returned"
        assert results[0].reason != ""

    def test_partially_returned_is_still_returnable(self) -> None:
        """An item with remaining quantity should still be returnable."""
        order = _make_order(
            delivery_date=datetime.now() - timedelta(days=5),
            articles=[_make_article(quantity=3, quantity_returned=1)],
        )
        results = evaluate_eligibility(order)
        assert results[0].returnable is True


class TestReturnWindow:
    """Items past the return window should not be returnable."""

    def test_expired_window_is_not_returnable(self) -> None:
        """Delivery 100 days ago — clearly outside any reasonable window."""
        order = _make_order(
            delivery_date=datetime.now() - timedelta(days=100),
            articles=[_make_article()],
        )
        results = evaluate_eligibility(order)
        assert results[0].returnable is False
        assert results[0].matched_rule == "return_window"
        assert results[0].reason != ""

    def test_recent_delivery_is_returnable(self) -> None:
        """Delivery 5 days ago — well within a typical return window."""
        order = _make_order(
            delivery_date=datetime.now() - timedelta(days=5),
            articles=[_make_article()],
        )
        results = evaluate_eligibility(order)
        assert results[0].returnable is True


class TestRegularItem:
    """A regular, non-digital, non-final-sale item within the return window
    should be returnable."""

    def test_regular_item_is_returnable(self) -> None:
        order = _make_order(
            delivery_date=datetime.now() - timedelta(days=5),
            articles=[_make_article()],
        )
        results = evaluate_eligibility(order)
        assert results[0].returnable is True
        assert results[0].matched_rule == ""
        assert results[0].reason == ""


class TestConfigurable:
    """Behavior is driven by config, not hardcoded."""

    def test_disabled_rule_makes_item_returnable(self) -> None:
        """Dropping the digital rule from config lets a digital item return."""
        config = _config(("return_window", "closed"))
        order = _make_order(
            delivery_date=datetime.now() - timedelta(days=5),
            articles=[_make_article(is_digital=True)],
        )
        result = evaluate_eligibility(order, config=config)[0]
        assert result.returnable is True

    def test_rule_order_controls_which_reason_wins(self) -> None:
        """Putting the window rule first changes the matched rule."""
        config = _config(
            ("return_window", "closed"),
            ("digital", "digital"),
            default_days=30,
        )
        order = _make_order(
            delivery_date=datetime.now() - timedelta(days=100),
            articles=[_make_article(is_digital=True)],
        )
        result = evaluate_eligibility(order, config=config)[0]
        assert result.matched_rule == "return_window"

    def test_window_length_comes_from_config(self) -> None:
        """A 7-day window rejects a 10-day-old delivery that 30 days would allow."""
        config = _config(("return_window", "closed"), default_days=7)
        order = _make_order(
            delivery_date=datetime.now() - timedelta(days=10),
            articles=[_make_article()],
        )
        result = evaluate_eligibility(order, config=config)[0]
        assert result.returnable is False


class TestReturnWindowBoundary:
    """The window check is inclusive of the final day."""

    def test_exactly_on_deadline_is_returnable(self) -> None:
        now = datetime(2026, 1, 31, 12, 0)
        order = _make_order(
            delivery_date=now - timedelta(days=30),
            articles=[_make_article()],
        )
        result = evaluate_eligibility(order, now=now, config=_config(
            ("return_window", "closed"), default_days=30,
        ))[0]
        assert result.returnable is True

    def test_one_second_past_deadline_is_not_returnable(self) -> None:
        now = datetime(2026, 1, 31, 12, 0)
        order = _make_order(
            delivery_date=now - timedelta(days=30, seconds=1),
            articles=[_make_article()],
        )
        result = evaluate_eligibility(order, now=now, config=_config(
            ("return_window", "closed"), default_days=30,
        ))[0]
        assert result.returnable is False


class TestPerCategoryWindow:
    """Check if per-category windows override the order-level default."""

    def test_electronics_uses_shorter_category_window(self) -> None:
        """Electronics get 14 days; a 20-day-old delivery is past it,
        even though the 30-day default would still allow it."""
        config = _config(
            ("return_window", "closed"),
            default_days=30,
            by_category={"electronics": 14},
        )
        order = _make_order(
            delivery_date=datetime.now() - timedelta(days=20),
            articles=[_make_article(category="electronics")],
        )
        result = evaluate_eligibility(order, config=config)[0]
        assert result.returnable is False
        assert result.matched_rule == "return_window"

    def test_apparel_uses_longer_category_window(self) -> None:
        """Apparel gets 45 days; a 30-day-old delivery is within it,
        even though the 14-day default would reject it."""
        config = _config(
            ("return_window", "closed"),
            default_days=14,
            by_category={"apparel": 45},
        )
        order = _make_order(
            delivery_date=datetime.now() - timedelta(days=30),
            articles=[_make_article(category="apparel")],
        )
        result = evaluate_eligibility(order, config=config)[0]
        assert result.returnable is True

    def test_unconfigured_category_falls_back_to_default(self) -> None:
        """A category without an override uses the order-level default window."""
        config = _config(
            ("return_window", "closed"),
            default_days=30,
            by_category={"electronics": 14},
        )
        order = _make_order(
            delivery_date=datetime.now() - timedelta(days=20),
            articles=[_make_article(category="general")],
        )
        result = evaluate_eligibility(order, config=config)[0]
        assert result.returnable is True
