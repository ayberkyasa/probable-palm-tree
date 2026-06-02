"""Tests for the order mapper."""

from typing import Any

from portal.services.mapper import map_order
from portal.types import Article


def _map_single(article: dict[str, Any]) -> Article:
    """Map one raw article (any shape) and return the resulting domain Article."""
    order = map_order(
        {"order_date": "2025-12-01T10:00:00Z", "articles": [article]}
    )
    return order.articles[0]


class TestMapOrderBasicFields:
    def test_order_number(self, raw_order_1001: dict[str, Any]) -> None:
        order = map_order(raw_order_1001)
        assert order.order_number == "RMA-1001"

    def test_email(self, raw_order_1001: dict[str, Any]) -> None:
        order = map_order(raw_order_1001)
        assert order.email == "alex@example.com"

    def test_recipient(self, raw_order_1001: dict[str, Any]) -> None:
        order = map_order(raw_order_1001)
        assert order.recipient == "Jane Doe"

    def test_dates_parsed(self, raw_order_1001: dict[str, Any]) -> None:
        order = map_order(raw_order_1001)
        assert order.order_date.year == 2025
        assert order.delivery_date.month == 12

    def test_article_count(self, raw_order_1001: dict[str, Any]) -> None:
        order = map_order(raw_order_1001)
        assert len(order.articles) == 3


class TestMapArticleBasicFields:
    def test_sku(self, raw_order_1001: dict[str, Any]) -> None:
        order = map_order(raw_order_1001)
        assert order.articles[0].sku == "TSHIRT-BLK-M"

    def test_name(self, raw_order_1001: dict[str, Any]) -> None:
        order = map_order(raw_order_1001)
        assert order.articles[0].name == "T-Shirt Black M"

    def test_price(self, raw_order_1001: dict[str, Any]) -> None:
        order = map_order(raw_order_1001)
        assert order.articles[0].price == 29.99

    def test_quantity(self, raw_order_1001: dict[str, Any]) -> None:
        order = map_order(raw_order_1001)
        assert order.articles[0].quantity == 2
        assert order.articles[0].quantity_returned == 0


class TestMapArticleMissingFields:
    """Derive is_digital / is_final_sale / category for every fixture article."""

    def test_tshirt(self, raw_order_1001: dict[str, Any]) -> None:
        """A plain apparel item: shippable, not final sale."""
        order = map_order(raw_order_1001)
        tshirt = order.articles[0]  # TSHIRT-BLK-M
        assert tshirt.category == "apparel"
        assert tshirt.is_digital is False
        assert tshirt.is_final_sale is False

    def test_ebook(self, raw_order_1001: dict[str, Any]) -> None:
        """The E-Book is a digital item with category 'digital'."""
        order = map_order(raw_order_1001)
        ebook = order.articles[1]  # EBOOK-RETURNS
        assert ebook.category == "digital"
        assert ebook.is_digital is True
        assert ebook.is_final_sale is False

    def test_hoodie(self, raw_order_1001: dict[str, Any]) -> None:
        order = map_order(raw_order_1001)
        hoodie = order.articles[2]  # HOODIE-NAV-L
        assert hoodie.category == "apparel"
        assert hoodie.is_digital is False
        assert hoodie.is_final_sale is False

    def test_clearance_sneakers(self, raw_order_1002: dict[str, Any]) -> None:
        """The Clearance Sneakers carry a 'final-sale' tag."""
        order = map_order(raw_order_1002)
        shoes = order.articles[0]  # SHOES-CLR-42
        assert shoes.category == "footwear"
        assert shoes.is_digital is False
        assert shoes.is_final_sale is True

    def test_jacket(self, raw_order_1002: dict[str, Any]) -> None:
        order = map_order(raw_order_1002)
        jacket = order.articles[1]  # JACKET-GRN-L
        assert jacket.category == "apparel"
        assert jacket.is_digital is False
        assert jacket.is_final_sale is False

    def test_scarf(self, raw_order_1002: dict[str, Any]) -> None:
        order = map_order(raw_order_1002)
        scarf = order.articles[2]  # SCARF-RED
        assert scarf.category == "accessories"
        assert scarf.is_digital is False
        assert scarf.is_final_sale is False

    def test_gift_card(self, raw_order_1003: dict[str, Any]) -> None:
        """A non-shippable gift card is digital and final-sale tagged."""
        order = map_order(raw_order_1003)
        giftcard = order.articles[0]  # GIFTCARD-50
        assert giftcard.category == "gift cards"
        assert giftcard.is_digital is True
        assert giftcard.is_final_sale is True

    def test_pants(self, raw_order_1003: dict[str, Any]) -> None:
        """A 'clearance' tag alone must NOT mark an item as final sale."""
        order = map_order(raw_order_1003)
        pants = order.articles[1]  # PANTS-BLU-32
        assert pants.category == "apparel"
        assert pants.is_digital is False
        assert pants.is_final_sale is False


class TestVariedPayloadShapes:
    """The mapper normalizes the same fact across differing upstream shapes.

    Resolution is an ordered chain: explicit field first, then derivations.
    """

    def test_explicit_flags_shape(self) -> None:
        """Live payload shape: explicit booleans and a category string."""
        article = _map_single(
            {
                "sku": "X",
                "digital": True,
                "final_sale": True,
                "category": "Apparel",
            }
        )
        assert article.is_digital is True
        assert article.is_final_sale is True
        assert article.category == "apparel"  # normalized to lower-case

    def test_explicit_flag_overrides_derivation(self) -> None:
        """An explicit ``final_sale: false`` wins over a final-sale tag."""
        article = _map_single(
            {"sku": "X", "final_sale": False, "tags": ["final-sale"]}
        )
        assert article.is_final_sale is False

    def test_digital_derived_from_requires_shipping(self) -> None:
        """No explicit flag: a non-shippable item is treated as digital."""
        article = _map_single({"sku": "X", "requires_shipping": False})
        assert article.is_digital is True

    def test_physical_when_requires_shipping_true(self) -> None:
        article = _map_single({"sku": "X", "requires_shipping": True})
        assert article.is_digital is False

    def test_final_sale_derived_from_tags(self) -> None:
        article = _map_single({"sku": "X", "tags": ["clearance", "final-sale"]})
        assert article.is_final_sale is True

    def test_category_derived_from_product_type_taxonomy(self) -> None:
        article = _map_single({"sku": "X", "product_type": "Footwear > Sneakers"})
        assert article.category == "footwear"

    def test_digital_derived_from_category_when_no_other_signal(self) -> None:
        """A digital taxonomy implies a digital good even without a flag."""
        article = _map_single({"sku": "X", "product_type": "Digital > Books"})
        assert article.is_digital is True

    def test_missing_fields_fall_back_to_safe_defaults(self) -> None:
        article = _map_single({"sku": "X"})
        assert article.is_digital is False
        assert article.is_final_sale is False
        assert article.category == ""

    def test_malformed_tags_are_tolerated(self) -> None:
        """A non-list ``tags`` value must not raise."""
        article = _map_single({"sku": "X", "tags": "final-sale"})
        assert article.is_final_sale is False
