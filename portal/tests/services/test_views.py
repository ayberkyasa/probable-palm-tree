"""Tests for the Django views."""

import pytest
from django.test import Client

pytestmark = pytest.mark.django_db


@pytest.fixture()
def client() -> Client:
    return Client()


class TestLookupView:
    def test_get_returns_200(self, client: Client) -> None:
        response = client.get("/returns/")
        assert response.status_code == 200

    def test_get_contains_form(self, client: Client) -> None:
        response = client.get("/returns/")
        assert b"order_number" in response.content

    def test_valid_email_redirects(self, client: Client) -> None:
        response = client.post(
            "/returns/",
            {
                "order_number": "RMA-1001",
                "identifier": "alex@example.com",
            },
        )
        assert response.status_code == 302
        assert "/articles/" in response.headers["Location"]

    def test_valid_zip_redirects(self, client: Client) -> None:
        response = client.post(
            "/returns/",
            {
                "order_number": "RMA-1001",
                "identifier": "10115",
            },
        )
        assert response.status_code == 302

    def test_invalid_credentials_shows_error(self, client: Client) -> None:
        response = client.post(
            "/returns/",
            {
                "order_number": "RMA-1001",
                "identifier": "wrong@example.com",
            },
        )
        assert response.status_code == 200
        assert b"not found" in response.content.lower()

    def test_empty_fields_returns_form(self, client: Client) -> None:
        response = client.post(
            "/returns/",
            {
                "order_number": "",
                "identifier": "",
            },
        )
        assert response.status_code == 200


class TestArticlesView:
    def test_unauthenticated_redirects(self, client: Client) -> None:
        response = client.get("/returns/RMA-1001/articles/")
        assert response.status_code == 302

    def test_authenticated_shows_articles(self, client: Client) -> None:
        # Log in first
        client.post(
            "/returns/",
            {
                "order_number": "RMA-1001",
                "identifier": "alex@example.com",
            },
        )
        response = client.get("/returns/RMA-1001/articles/")
        assert response.status_code == 200
        assert b"TSHIRT-BLK-M" in response.content


class TestReturnFlow:
    @staticmethod
    def _login(client: Client) -> None:
        client.post(
            "/returns/",
            {"order_number": "RMA-1001", "identifier": "alex@example.com"},
        )

    def test_full_flow_select_confirm_submit_success(self, client: Client) -> None:
        self._login(client)

        # Select an eligible item -> confirmation page.
        confirm = client.post(
            "/returns/RMA-1001/return/confirm/",
            {"items": ["TSHIRT-BLK-M"], "qty_TSHIRT-BLK-M": "1"},
        )
        assert confirm.status_code == 200
        assert b"Confirm your return" in confirm.content
        assert b"TSHIRT-BLK-M" in confirm.content

        # Submit -> PRG redirect to the success page.
        submit = client.post(
            "/returns/RMA-1001/return/submit/",
            {"items": ["TSHIRT-BLK-M"], "qty_TSHIRT-BLK-M": "1"},
        )
        assert submit.status_code == 302
        assert submit.headers["Location"].endswith("/return/success/")

        # Success page shows a confirmation number and the item.
        success = client.get("/returns/RMA-1001/return/success/")
        assert success.status_code == 200
        assert b"RET-" in success.content
        assert b"TSHIRT-BLK-M" in success.content

    def test_confirm_rejects_ineligible_item(self, client: Client) -> None:
        """The e-book is digital; the server must refuse it even if posted."""
        self._login(client)
        response = client.post(
            "/returns/RMA-1001/return/confirm/",
            {"items": ["EBOOK-RETURNS"], "qty_EBOOK-RETURNS": "1"},
        )
        assert response.status_code == 200
        assert b"Confirm your return" not in response.content
        assert b"not eligible" in response.content

    def test_submit_rejects_ineligible_item(self, client: Client) -> None:
        """Defense in depth: submit re-validates, not just confirm."""
        self._login(client)
        response = client.post(
            "/returns/RMA-1001/return/submit/",
            {"items": ["EBOOK-RETURNS"], "qty_EBOOK-RETURNS": "1"},
        )
        assert response.status_code == 200
        assert b"not eligible" in response.content

    def test_empty_selection_shows_error(self, client: Client) -> None:
        self._login(client)
        response = client.post("/returns/RMA-1001/return/confirm/", {})
        assert response.status_code == 200
        assert b"Select at least one item" in response.content

    def test_confirm_requires_prior_lookup(self, client: Client) -> None:
        response = client.post(
            "/returns/RMA-1001/return/confirm/",
            {"items": ["TSHIRT-BLK-M"], "qty_TSHIRT-BLK-M": "1"},
        )
        assert response.status_code == 302

    def test_cannot_submit_against_another_order(self, client: Client) -> None:
        """SEC-001 applies to the flow too: only the looked-up order is allowed."""
        self._login(client)  # authenticated for RMA-1001
        response = client.post(
            "/returns/RMA-1002/return/submit/",
            {"items": ["SHOES-CLR-42"], "qty_SHOES-CLR-42": "1"},
        )
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/returns/")

    def test_success_without_submission_redirects(self, client: Client) -> None:
        self._login(client)
        response = client.get("/returns/RMA-1001/return/success/")
        assert response.status_code == 302

    def test_confirm_get_redirects_to_articles(self, client: Client) -> None:
        """confirm/submit are POST-only; a direct GET redirects, not 405s."""
        self._login(client)
        response = client.get("/returns/RMA-1001/return/confirm/")
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/articles/")

    def test_submit_get_redirects_to_articles(self, client: Client) -> None:
        self._login(client)
        response = client.get("/returns/RMA-1001/return/submit/")
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/articles/")
