# mypy: disable-error-code="misc,untyped-decorator"
from __future__ import annotations

from typing import Any

from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.reverse import reverse

from portal.forms import LookupForm
from portal.services.authz import SESSION_ORDER_KEY, session_owns_order
from portal.services.eligibility import evaluate_eligibility
from portal.services.order_store import find_order, get_order
from portal.types import ArticleEligibility


class LookupRequestSerializer(serializers.Serializer[dict[str, Any]]):
    order_number = serializers.CharField()
    identifier = serializers.CharField()


class LookupResponseSerializer(serializers.Serializer[dict[str, Any]]):
    order_number = serializers.CharField()
    articles_url = serializers.CharField()


class ArticleSerializer(serializers.Serializer[dict[str, Any]]):
    sku = serializers.CharField()
    name = serializers.CharField()
    quantity = serializers.IntegerField()
    quantity_returned = serializers.IntegerField()
    price = serializers.FloatField()
    is_digital = serializers.BooleanField()
    is_final_sale = serializers.BooleanField()
    category = serializers.CharField()


class EligibilityEntrySerializer(serializers.Serializer[ArticleEligibility]):
    article = ArticleSerializer()
    returnable = serializers.BooleanField()
    reason = serializers.CharField()
    matched_rule = serializers.CharField()
    remaining_qty = serializers.SerializerMethodField()
    quantity_options = serializers.SerializerMethodField()
    selectable = serializers.SerializerMethodField()

    def get_remaining_qty(self, obj: ArticleEligibility) -> int:
        return max(obj.article.quantity - obj.article.quantity_returned, 0)

    def get_quantity_options(self, obj: ArticleEligibility) -> list[int]:
        return list(range(1, self.get_remaining_qty(obj) + 1))

    def get_selectable(self, obj: ArticleEligibility) -> bool:
        return obj.returnable and self.get_remaining_qty(obj) > 0


class OrderSerializer(serializers.Serializer[dict[str, Any]]):
    order_number = serializers.CharField()
    email = serializers.CharField()
    recipient = serializers.CharField()
    zip = serializers.CharField()
    street = serializers.CharField()
    city = serializers.CharField()
    order_date = serializers.DateTimeField()
    delivery_date = serializers.DateTimeField()


class ArticlesResponseSerializer(serializers.Serializer[dict[str, Any]]):
    order = OrderSerializer()
    results = EligibilityEntrySerializer(many=True)


class ReturnsViewSet(viewsets.ViewSet):
    """Headless endpoints mirroring the lookup/articles browser flow."""

    @action(detail=False, methods=["post"], url_path="lookup")
    def lookup(self, request: Request) -> Response:
        request_serializer = LookupRequestSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)

        form = LookupForm(request_serializer.validated_data)
        if not form.is_valid():
            return Response(form.errors, status=status.HTTP_400_BAD_REQUEST)

        order = find_order(
            form.cleaned_data["order_number"],
            form.cleaned_data["identifier"],
        )
        if order is None:
            return Response(
                {"detail": "Order not found or credentials do not match."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        request.session[SESSION_ORDER_KEY] = order.order_number

        payload = {
            "order_number": order.order_number,
            "articles_url": reverse(
                "returns-articles",
                kwargs={"pk": order.order_number},
                request=request,
            ),
        }
        response_serializer = LookupResponseSerializer(payload)
        return Response(response_serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="articles")
    def articles(self, request: Request, pk: str | None = None) -> Response:
        order_number = pk or ""
        if not session_owns_order(
            request.session.get(SESSION_ORDER_KEY), order_number
        ):
            return Response(
                {"detail": "Order lookup is required before viewing articles."},
                status=status.HTTP_403_FORBIDDEN,
            )

        order = get_order(order_number)
        if order is None:
            return Response(
                {"detail": "Order not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        results = evaluate_eligibility(order)
        response_serializer = ArticlesResponseSerializer(
            {"order": order, "results": results}
        )
        return Response(response_serializer.data, status=status.HTTP_200_OK)