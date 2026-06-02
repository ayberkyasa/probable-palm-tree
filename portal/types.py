"""Business datatypes for the returns portal."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Article:
    """A single article (line item) in an order."""

    sku: str
    name: str
    quantity: int
    quantity_returned: int
    price: float

    is_digital: bool = False
    is_final_sale: bool = False
    category: str = ""


@dataclass
class Order:
    """A mapped customer order."""

    order_number: str
    email: str
    recipient: str
    zip: str
    street: str
    city: str
    order_date: datetime
    delivery_date: datetime
    articles: list[Article] = field(default_factory=list)


@dataclass
class ArticleEligibility:
    """Result of evaluating return eligibility for a single article."""

    article: Article
    returnable: bool
    reason: str  # human-readable explanation (empty string when returnable)
    matched_rule: str  # identifier of the rule that matched (empty when returnable)


@dataclass(frozen=True)
class ReturnLine:
    """One line of a return request: an article and the quantity to return."""

    sku: str
    name: str
    quantity: int
    price: float

    @property
    def line_total(self) -> float:
        return round(self.price * self.quantity, 2)


@dataclass(frozen=True)
class ReturnRequest:
    """A validated, customer-submitted return for one order."""

    order_number: str
    lines: list[ReturnLine]

    @property
    def total_quantity(self) -> int:
        return sum(line.quantity for line in self.lines)

    @property
    def total_value(self) -> float:
        return round(sum(line.line_total for line in self.lines), 2)
