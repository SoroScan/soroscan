"""Tests for GET /v1/ledgers/{sequence}."""

from datetime import datetime, timezone

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from soroscan.ingest.tests.factories import ContractEventFactory


@pytest.fixture
def api_client():
    return APIClient()


def ledger_url(sequence):
    return reverse("v1-ledger-detail", kwargs={"sequence": sequence})


@pytest.mark.django_db
def test_found_ledger_returns_indexed_summary(api_client):
    ledger_sequence = 123456
    ContractEventFactory(
        ledger=ledger_sequence,
        timestamp=datetime(2025, 1, 1, tzinfo=timezone.utc),
        tx_hash="a" * 64,
    )
    ContractEventFactory(
        ledger=ledger_sequence,
        timestamp=datetime(2025, 1, 2, tzinfo=timezone.utc),
        tx_hash="a" * 64,
    )
    ContractEventFactory(
        ledger=ledger_sequence,
        timestamp=datetime(2025, 1, 3, tzinfo=timezone.utc),
        tx_hash="b" * 64,
    )

    response = api_client.get(ledger_url(str(ledger_sequence)))

    assert response.status_code == status.HTTP_200_OK
    assert response.data["sequence"] == ledger_sequence
    assert response.data["closedAt"] == "2025-01-03T00:00:00Z"
    assert response.data["eventCount"] == 3
    assert response.data["transactionCount"] == 2


@pytest.mark.django_db
def test_unknown_ledger_returns_404(api_client):
    response = api_client.get(ledger_url("999999"))

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.data == {"code": "NOT_FOUND", "message": "Ledger not found"}


@pytest.mark.django_db
@pytest.mark.parametrize("sequence", ["not-a-number", "-1"])
def test_invalid_ledger_sequence_returns_404(api_client, sequence):
    response = api_client.get(ledger_url(sequence))

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.data == {"code": "NOT_FOUND", "message": "Ledger not found"}
