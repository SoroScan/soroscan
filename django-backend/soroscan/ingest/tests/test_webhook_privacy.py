"""Webhook subscriptions (target URLs, ack headers) are private to their owner."""

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from .factories import TrackedContractFactory, UserFactory, WebhookSubscriptionFactory


@pytest.fixture
def owner():
    return UserFactory()


@pytest.fixture
def other():
    return UserFactory()


@pytest.fixture
def owners_webhook(owner):
    contract = TrackedContractFactory(owner=owner)
    return WebhookSubscriptionFactory(
        contract=contract,
        target_url="https://owner.example/hook",
        ack_header_value="owner-ack-value",
    )


@pytest.fixture
def others_webhook(other):
    contract = TrackedContractFactory(owner=other)
    return WebhookSubscriptionFactory(
        contract=contract,
        target_url="https://victim.example/hook",
        ack_header_value="victim-ack-value",
    )


def _client(user=None):
    client = APIClient()
    if user is not None:
        client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
class TestWebhookPrivacy:
    def test_anonymous_cannot_list_webhooks(self, owners_webhook):
        response = _client().get(reverse("webhook-list"))
        assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
        assert "owner.example" not in response.content.decode()

    def test_anonymous_cannot_retrieve_a_webhook(self, owners_webhook):
        response = _client().get(reverse("webhook-detail", args=[owners_webhook.pk]))
        assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)

    def test_list_only_returns_the_callers_webhooks(self, owner, owners_webhook, others_webhook):
        response = _client(owner).get(reverse("webhook-list"))
        assert response.status_code == status.HTTP_200_OK
        body = response.content.decode()
        assert [w["id"] for w in response.data["results"]] == [owners_webhook.pk]
        assert "victim.example" not in body
        assert "victim-ack-value" not in body

    def test_cannot_retrieve_another_users_webhook(self, owner, others_webhook):
        response = _client(owner).get(reverse("webhook-detail", args=[others_webhook.pk]))
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_other_read_actions_are_scoped_too(self, owner, others_webhook):
        response = _client(owner).get(reverse("webhook-deliveries", args=[others_webhook.pk]))
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_staff_can_list_every_webhook(self, owners_webhook, others_webhook):
        staff = UserFactory(is_staff=True)
        response = _client(staff).get(reverse("webhook-list"))
        assert response.status_code == status.HTTP_200_OK
        ids = {w["id"] for w in response.data["results"]}
        assert ids == {owners_webhook.pk, others_webhook.pk}
