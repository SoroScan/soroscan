"""SSRF guard for user-supplied webhook and alert URLs."""

from unittest.mock import patch

import pytest
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from soroscan.ingest.url_safety import UnsafeOutboundURL, check_outbound_url

from .factories import TrackedContractFactory, UserFactory

UNSAFE = [
    "http://127.0.0.1/hook",
    "http://127.1.2.3:8000/",
    "http://localhost:8000/admin/",
    "http://app.localhost/",
    "http://169.254.169.254/latest/meta-data/",  # cloud metadata
    "http://10.0.0.5/",
    "http://172.16.0.1/",
    "http://192.168.1.1/",
    "http://100.64.0.1/",  # carrier-grade NAT
    "http://0.0.0.0/",
    "http://[::1]/",
    "http://[fe80::1]/",
    "http://[::ffff:127.0.0.1]/",  # IPv4-mapped loopback
    "http://redis:6379/",  # single-label internal name
    "http://db.internal/",
    "ftp://example.com/file",
    "file:///etc/passwd",
    "gopher://example.com/",
    "https://user:secret@example.com/",
    "http:///nohost",
    "",
]

SAFE = ["https://example.com/hook", "http://example.org:8080/a?b=c", "https://[2606:4700:4700::1111]/"]


@pytest.mark.parametrize("url", UNSAFE)
def test_unsafe_urls_are_rejected(url):
    with pytest.raises(UnsafeOutboundURL):
        check_outbound_url(url)


@pytest.mark.parametrize("url", SAFE)
def test_public_urls_are_allowed(url):
    assert check_outbound_url(url) == url


@override_settings(OUTBOUND_URL_ALLOW_PRIVATE=True)
def test_private_targets_can_be_allowed_for_local_development():
    assert check_outbound_url("http://localhost:9000/hook")


@override_settings(OUTBOUND_URL_RESOLVE_DNS=True)
def test_host_names_resolving_to_private_addresses_are_rejected():
    fake = [(2, 1, 6, "", ("10.1.2.3", 0))]
    with patch("socket.getaddrinfo", return_value=fake):
        with pytest.raises(UnsafeOutboundURL, match="resolves"):
            check_outbound_url("https://rebind.example.com/")


@override_settings(OUTBOUND_URL_RESOLVE_DNS=True)
def test_any_private_address_in_the_dns_answer_is_enough_to_reject():
    fake = [(2, 1, 6, "", ("93.184.216.34", 0)), (2, 1, 6, "", ("127.0.0.1", 0))]
    with patch("socket.getaddrinfo", return_value=fake):
        with pytest.raises(UnsafeOutboundURL):
            check_outbound_url("https://mixed.example.com/")


@override_settings(OUTBOUND_URL_RESOLVE_DNS=True)
def test_public_resolution_is_allowed_and_unresolvable_hosts_are_rejected():
    with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 0))]):
        assert check_outbound_url("https://ok.example.com/")
    import socket

    with patch("socket.getaddrinfo", side_effect=socket.gaierror("nope")):
        with pytest.raises(UnsafeOutboundURL, match="resolve"):
            check_outbound_url("https://missing.example.com/")


def test_an_unsafe_url_is_a_requests_error_so_existing_handlers_catch_it():
    import requests

    assert issubclass(UnsafeOutboundURL, requests.RequestException)


@pytest.mark.django_db
class TestApiRejectsUnsafeTargets:
    def _client(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_webhook_with_internal_target_is_rejected(self):
        user = UserFactory()
        contract = TrackedContractFactory(owner=user)
        response = self._client(user).post(
            reverse("webhook-list"),
            {"contract": contract.pk, "target_url": "http://169.254.169.254/latest/"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "target_url" in response.data

    def test_webhook_with_public_target_is_accepted(self):
        user = UserFactory()
        contract = TrackedContractFactory(owner=user)
        response = self._client(user).post(
            reverse("webhook-list"),
            {"contract": contract.pk, "target_url": "https://example.com/hook", "event_type": "swap"},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data

    def test_alert_rule_with_internal_webhook_target_is_rejected(self):
        user = UserFactory()
        contract = TrackedContractFactory(owner=user)
        response = self._client(user).post(
            reverse("alert-rule-list"),
            {
                "contract": contract.pk,
                "name": "r",
                "condition": {"op": "eq", "field": "event_type", "value": "swap"},
                "action_type": "webhook",
                "action_target": "http://localhost:8000/admin/",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "action_target" in response.data


@pytest.mark.django_db
def test_delivery_to_an_unsafe_stored_url_sends_nothing():
    """A URL saved before the guard existed must still never be requested."""
    from soroscan.ingest.tasks import _send_webhook_alert

    with patch("requests.post") as post:
        with pytest.raises(UnsafeOutboundURL):
            _send_webhook_alert("http://10.0.0.8/internal", {"rule": "r"})
    post.assert_not_called()
