import uuid

from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views import View

from portal.forms import LookupForm
from portal.services.authz import SESSION_ORDER_KEY, session_owns_order
from portal.services.eligibility import evaluate_eligibility
from portal.services.order_store import find_order, get_order
from portal.services.returns import ReturnValidationError, build_return_request
from portal.types import ArticleEligibility, Order, ReturnRequest

# Session key holding the just-submitted return summary for the success page.
_SESSION_RETURN_KEY = "last_return"


class OrderScopedView(View):
    """Base for views that act on a single, session-authorized order."""

    def authorized_order(
        self, request: HttpRequest, order_number: str
    ) -> Order | None:
        """Return the order only if the session proved access to it."""
        if not session_owns_order(
            request.session.get(SESSION_ORDER_KEY), order_number
        ):
            return None
        return get_order(order_number)

    def render_articles(
        self, request: HttpRequest, order: Order, *, error: str | None = None
    ) -> HttpResponse:
        results = evaluate_eligibility(order)
        return render(
            request,
            "returns/articles.html",
            {
                "order": order,
                "results": results,
                "article_rows": self._article_rows(results),
                "error": error,
            },
        )

    @staticmethod
    def _article_rows(results: list[ArticleEligibility]) -> list[dict[str, object]]:
        rows: list[dict[str, object]] = []
        for result in results:
            remaining_qty = max(
                result.article.quantity - result.article.quantity_returned, 0
            )
            rows.append(
                {
                    "result": result,
                    "remaining_qty": remaining_qty,
                    "quantity_options": list(range(1, remaining_qty + 1)),
                    "selectable": result.returnable and remaining_qty > 0,
                }
            )
        return rows

    @staticmethod
    def parse_selections(request: HttpRequest) -> dict[str, int]:
        """Read the posted ``items`` skus and their ``qty_<sku>`` quantities."""
        selections: dict[str, int] = {}
        for sku in request.POST.getlist("items"):
            raw = request.POST.get(f"qty_{sku}", "1")
            try:
                selections[sku] = int(raw)
            except (TypeError, ValueError):
                selections[sku] = 0
        return selections


class LookupView(View):
    """Order lookup page – validates order number + email / zip."""

    def get(self, request: HttpRequest) -> HttpResponse:
        return render(request, "returns/lookup.html", {"form": LookupForm()})

    def post(self, request: HttpRequest) -> HttpResponse:
        form = LookupForm(request.POST)
        if form.is_valid():
            order = find_order(
                form.cleaned_data["order_number"],
                form.cleaned_data["identifier"],
            )
            if order is None:
                form.add_error(None, "Order not found or credentials do not match.")
            else:
                request.session[SESSION_ORDER_KEY] = order.order_number
                return redirect("articles", order_number=order.order_number)

        return render(request, "returns/lookup.html", {"form": form})


class ArticlesView(OrderScopedView):
    """Articles page – shows items in the order with eligibility info."""

    def get(self, request: HttpRequest, order_number: str) -> HttpResponse:
        order = self.authorized_order(request, order_number)
        if order is None:
            return redirect("lookup")
        return self.render_articles(request, order)


class ReturnConfirmView(OrderScopedView):
    """Validate the selection server-side and show a confirmation summary."""

    def get(self, request: HttpRequest, order_number: str) -> HttpResponse:
        return redirect("articles", order_number=order_number)

    def post(self, request: HttpRequest, order_number: str) -> HttpResponse:
        order = self.authorized_order(request, order_number)
        if order is None:
            return redirect("lookup")

        try:
            return_request = build_return_request(
                order, self.parse_selections(request)
            )
        except ReturnValidationError as exc:
            return self.render_articles(request, order, error=str(exc))

        return render(
            request,
            "returns/confirm.html",
            {"order": order, "return_request": return_request},
        )


class ReturnSubmitView(OrderScopedView):
    """Re-validate and register the return, then redirect to the success page."""

    def get(self, request: HttpRequest, order_number: str) -> HttpResponse:
        return redirect("articles", order_number=order_number)

    def post(self, request: HttpRequest, order_number: str) -> HttpResponse:
        order = self.authorized_order(request, order_number)
        if order is None:
            return redirect("lookup")

        try:
            return_request = build_return_request(
                order, self.parse_selections(request)
            )
        except ReturnValidationError as exc:
            return self.render_articles(request, order, error=str(exc))

        confirmation_id = "RET-" + uuid.uuid4().hex[:8].upper()
        request.session[_SESSION_RETURN_KEY] = self._serialize_return(
            confirmation_id, return_request
        )
        return redirect("return_success", order_number=order_number)

    @staticmethod
    def _serialize_return(
        confirmation_id: str, return_request: ReturnRequest
    ) -> dict[str, object]:
        """Plain, JSON-serializable summary for the session / success page."""
        return {
            "confirmation_id": confirmation_id,
            "order_number": return_request.order_number,
            "lines": [
                {
                    "sku": line.sku,
                    "name": line.name,
                    "quantity": line.quantity,
                    "price": line.price,
                    "line_total": line.line_total,
                }
                for line in return_request.lines
            ],
            "total_quantity": return_request.total_quantity,
            "total_value": return_request.total_value,
        }


class ReturnSuccessView(OrderScopedView):
    """Show the confirmation for a just-submitted return (one-time, from session)."""

    def get(self, request: HttpRequest, order_number: str) -> HttpResponse:
        if self.authorized_order(request, order_number) is None:
            return redirect("lookup")

        payload = request.session.pop(_SESSION_RETURN_KEY, None)
        if not payload:
            return redirect("articles", order_number=order_number)

        return render(
            request,
            "returns/success.html",
            {"order_number": order_number, "return_summary": payload},
        )
