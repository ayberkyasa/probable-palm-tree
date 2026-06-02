"""Map a raw upstream order payload to our domain model.

This is the returns portal's anti-corruption boundary: a thin adapter for the
demo payloads, keeping raw upstream shapes out of the domain. Multi-source
normalization belongs in an upstream ingestion service, not here. See
DECISIONS.md #2.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from portal.types import Article, Order


def _parse_dt(value: str) -> datetime:
    """Parse an ISO-8601 string, discarding timezone info for simplicity."""
    return datetime.fromisoformat(value).replace(tzinfo=None)


def _as_dict(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list_of_dicts(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _as_str(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return str(value)
    return ""


def _as_int(value: object, default: int = 0) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    return default


def _as_float(value: object, default: float = 0.0) -> float:
    if isinstance(value, bool):
        return float(int(value))
    if isinstance(value, (int, float)):
        return float(value)
    return default


# Feeds express the same fact differently (an explicit boolean here, a tag or
# taxonomy string there). Each derived field is resolved through an ordered
# chain: explicit field first, then looser derivations. A new shape is a new
# step in a chain, not a rewrite.

# Tags that mark an item as final sale across the shapes we have seen.
_FINAL_SALE_TAGS = {"final-sale", "final_sale"}

# Category names that imply a non-shippable, digital good.
_DIGITAL_CATEGORIES = {"digital", "gift card", "gift cards"}


def _explicit_flag(item: dict[str, Any], *keys: str) -> bool | None:
    """Return the first explicit boolean among *keys*, or ``None`` if absent.

    ``None`` (rather than ``False``) lets callers distinguish "the feed said
    false" from "the feed didn't say" and fall through to a derivation.
    """
    for key in keys:
        value = item.get(key)
        if isinstance(value, bool):
            return value
    return None


def _tags(item: dict[str, Any]) -> set[str]:
    """Lower-cased tag set, tolerant of a missing or malformed ``tags`` field."""
    raw = item.get("tags")
    if not isinstance(raw, list):
        return set()
    return {tag.lower() for tag in raw if isinstance(tag, str)}


def _category_path(item: dict[str, Any]) -> list[str]:
    """Split a ``product_type`` taxonomy such as ``"Apparel > T-Shirts"``."""
    product_type = _as_str(item.get("product_type"))
    if not product_type:
        return []
    return [segment.strip() for segment in product_type.split(">") if segment.strip()]


def _resolve_category(item: dict[str, Any]) -> str:
    # 1. Explicit category field (live upstream payload).
    explicit = _as_str(item.get("category"))
    if explicit:
        return explicit.lower()
    # 2. Derive from the product-type taxonomy ("Apparel > T-Shirts" -> "apparel").
    path = _category_path(item)
    if path:
        return path[0].lower()
    return ""


def _resolve_is_digital(item: dict[str, Any], category: str) -> bool:
    # 1. Explicit flag wins.
    explicit = _explicit_flag(item, "digital", "is_digital")
    if explicit is not None:
        return explicit
    # 2. Digital goods don't ship.
    requires_shipping = item.get("requires_shipping")
    if isinstance(requires_shipping, bool):
        return not requires_shipping
    # 3. Category taxonomy implies a digital good.
    return category in _DIGITAL_CATEGORIES


def _resolve_is_final_sale(item: dict[str, Any]) -> bool:
    # 1. Explicit flag wins.
    explicit = _explicit_flag(item, "final_sale", "is_final_sale")
    if explicit is not None:
        return explicit
    # 2. Otherwise look for a final-sale marker among the tags.
    return bool(_tags(item) & _FINAL_SALE_TAGS)


def map_order(raw: dict[str, Any]) -> Order:
    """Map a raw order dict (from ``orders_raw.json``) to an :class:`Order`.

    The raw payload comes from an upstream system.  This mapper converts it
    into our internal domain representation.
    """
    customer = _as_dict(raw.get("customer"))

    recipient = _as_str(raw.get("recipient"))
    if not recipient:
        first_name = _as_str(customer.get("first_name"))
        last_name = _as_str(customer.get("last_name"))
        recipient = " ".join(part for part in [first_name, last_name] if part)

    street = _as_str(raw.get("street"))
    if not street:
        address_line = _as_str(customer.get("address_line"))
        address_extra = _as_str(customer.get("address_line_extra"))
        street = ", ".join(part for part in [address_line, address_extra] if part)

    zip_code = _as_str(raw.get("zip")) or _as_str(customer.get("postal_code"))
    city = _as_str(raw.get("city")) or _as_str(customer.get("city"))

    order_date_raw = _as_str(raw.get("order_date"))
    order_date = _parse_dt(order_date_raw)

    articles: list[Article] = []

    for item in _as_list_of_dicts(raw.get("articles")):
        category = _resolve_category(item)
        articles.append(
            Article(
                sku=_as_str(item.get("sku")),
                name=_as_str(item.get("name")),
                quantity=_as_int(item.get("quantity"), default=1),
                quantity_returned=_as_int(item.get("quantity_returned"), default=0),
                price=_as_float(item.get("price")),
                is_digital=_resolve_is_digital(item, category),
                is_final_sale=_resolve_is_final_sale(item),
                category=category,
            )
        )

    # Derive the effective delivery date from the most recent fulfillment.
    fulfillments = _as_list_of_dicts(raw.get("fulfillments"))
    delivery_date: datetime | None = None
    for f in fulfillments:
        delivered_at = _as_str(f.get("delivered_at"))
        if delivered_at:
            dt = _parse_dt(delivered_at)
            if delivery_date is None or dt > delivery_date:
                delivery_date = dt

    if delivery_date is None:
        delivered_at = _as_str(raw.get("delivered_at"))
        if delivered_at:
            delivery_date = _parse_dt(delivered_at)

    return Order(
        order_number=_as_str(raw.get("order_number")),
        email=_as_str(raw.get("email")),
        recipient=recipient,
        zip=zip_code,
        street=street,
        city=city,
        order_date=order_date,
        delivery_date=delivery_date or order_date,
        articles=articles,
    )
