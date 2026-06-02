"""Return eligibility engine.
See DECISIONS.md #3
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator

from portal.types import Article, ArticleEligibility, Order

# Identifiers of the rules this engine knows how to evaluate. Each must have an
# implementation in ``_PREDICATES`` below (enforced at import time).
RuleId = Literal["digital", "final_sale", "already_returned", "return_window"]


# --------------------------------------------------------------------------- #
# Configuration schema
# --------------------------------------------------------------------------- #
class ReturnWindow(BaseModel):
    """Allowed return window. Per-category overrides come in BR-004."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    default_days: PositiveInt
    by_category: dict[str, PositiveInt] = Field(default_factory=dict)

    def days_for(self, category: str) -> int:
        """Window for *category*, falling back to the order-level default."""
        return self.by_category.get(category, self.default_days)


class RuleSpec(BaseModel):
    """A single configured rule: which predicate to run and what to tell the user."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: RuleId
    reason: str


class RulesConfig(BaseModel):
    """The full eligibility configuration."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    return_window: ReturnWindow
    rules: tuple[RuleSpec, ...]

    @model_validator(mode="after")
    def _no_duplicate_rules(self) -> RulesConfig:
        ids = [rule.id for rule in self.rules]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate rule ids in eligibility config")
        return self


_CONFIG_PATH = Path(__file__).resolve().parent.parent / "data" / "return_rules.yaml"


@cache
def load_rules_config(path: Path = _CONFIG_PATH) -> RulesConfig:
    """Load and validate the rules config (cached per path)."""
    with path.open() as f:
        raw = yaml.safe_load(f)
    return RulesConfig.model_validate(raw)


# --------------------------------------------------------------------------- #
# Rule predicates
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class _RuleContext:
    """Everything a predicate needs beyond the article itself."""

    order: Order
    window: ReturnWindow
    now: datetime


def _blocks_digital(article: Article, ctx: _RuleContext) -> bool:
    return article.is_digital


def _blocks_final_sale(article: Article, ctx: _RuleContext) -> bool:
    return article.is_final_sale


def _blocks_already_returned(article: Article, ctx: _RuleContext) -> bool:
    return article.quantity_returned >= article.quantity


def _blocks_return_window(article: Article, ctx: _RuleContext) -> bool:
    deadline = ctx.order.delivery_date + timedelta(
        days=ctx.window.days_for(article.category)
    )
    return ctx.now > deadline


_Predicate = Callable[[Article, _RuleContext], bool]

# Each predicate returns True when the rule blocks the return.
_PREDICATES: dict[RuleId, _Predicate] = {
    "digital": _blocks_digital,
    "final_sale": _blocks_final_sale,
    "already_returned": _blocks_already_returned,
    "return_window": _blocks_return_window,
}

# Every configurable rule id must have an implementation.
assert set(_PREDICATES) == set(get_args(RuleId))


# --------------------------------------------------------------------------- #
# Evaluator
# --------------------------------------------------------------------------- #
def evaluate_eligibility(
    order: Order,
    *,
    now: datetime | None = None,
    config: RulesConfig | None = None,
) -> list[ArticleEligibility]:
    """Evaluate return eligibility for every article in *order*.

    Args:
        order: The order whose articles to evaluate.
        now: Reference time for the return-window check (defaults to current
            time); injectable for deterministic tests.
        config: Rules configuration (defaults to the loaded YAML config);
            injectable to test alternative rule sets.

    Returns:
        One :class:`ArticleEligibility` per article, in order.
    """
    rules_config = config if config is not None else load_rules_config()
    ctx = _RuleContext(
        order=order,
        window=rules_config.return_window,
        now=now if now is not None else datetime.now(),
    )
    return [
        _evaluate_article(article, rules_config.rules, ctx)
        for article in order.articles
    ]


def _evaluate_article(
    article: Article,
    rules: tuple[RuleSpec, ...],
    ctx: _RuleContext,
) -> ArticleEligibility:
    for rule in rules:
        if _PREDICATES[rule.id](article, ctx):
            return ArticleEligibility(
                article=article,
                returnable=False,
                reason=rule.reason,
                matched_rule=rule.id,
            )
    return ArticleEligibility(
        article=article,
        returnable=True,
        reason="",
        matched_rule="",
    )
