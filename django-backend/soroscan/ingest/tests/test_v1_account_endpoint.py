"""Tests for GET /v1/accounts/{accountId}."""

from datetime import datetime, timezone

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from soroscan.ingest.models import ContractEvent, ContractInvocation
from soroscan.ingest.tests.factories import ContractEventFactory, TrackedContractFactory


KNOWN_ACCOUNT = "G" + "A" * 55
UNKNOWN_ACCOUNT = "G" + "B" * 55


@pytest.fixture
def api_client():
    return APIClient()


def account_url(account_id):
    return reverse("v1-account-detail", kwargs={"account_id": account_id})


@pytest.mark.django_db
def test_invalid_account_returns_400(api_client):
    response = api_client.get(account_url("not-an-account"))

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {
        "code": "INVALID_ACCOUNT",
        "message": "Invalid Stellar account ID",
    }


@pytest.mark.django_db
def test_unknown_account_returns_404(api_client):
    response = api_client.get(account_url(UNKNOWN_ACCOUNT))

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.data == {"code": "NOT_FOUND", "message": "Account not found"}


@pytest.mark.django_db
def test_account_payload_summary_uses_first_last_and_contract_count(api_client):
    contract_a = TrackedContractFactory()
    contract_b = TrackedContractFactory()
    older = ContractEventFactory(
        contract=contract_a,
        ledger=100,
        timestamp=datetime(2025, 1, 1, tzinfo=timezone.utc),
        payload={"from": KNOWN_ACCOUNT, "amount": 10},
    )
    newer = ContractEventFactory(
        contract=contract_b,
        ledger=250,
        timestamp=datetime(2025, 2, 1, tzinfo=timezone.utc),
        payload={"nested": {"recipient": KNOWN_ACCOUNT}},
    )
    ContractEventFactory(
        contract=contract_a,
        ledger=300,
        timestamp=datetime(2025, 3, 1, tzinfo=timezone.utc),
        payload={"unrelated": "address"},
    )

    response = api_client.get(account_url(KNOWN_ACCOUNT))

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {
        "id": KNOWN_ACCOUNT,
        "sequence": "",
        "balances": [],
        "subentryCount": 0,
        "inflationDest": None,
        "homeDomain": None,
        "lastModifiedLedger": 250,
        "lastModifiedAt": "2025-02-01T00:00:00Z",
        "contractInteractions": 2,
    }
    assert ContractEvent.objects.filter(pk__in=[older.pk, newer.pk]).count() == 2


@pytest.mark.django_db
def test_account_source_invocation_is_indexed(api_client):
    contract = TrackedContractFactory()
    ContractInvocation.objects.create(
        tx_hash="a" * 64,
        caller=KNOWN_ACCOUNT,
        contract=contract,
        function_name="transfer",
        parameters={},
        ledger_sequence=500,
    )

    response = api_client.get(account_url(KNOWN_ACCOUNT))

    assert response.status_code == status.HTTP_200_OK
    assert response.data["lastModifiedLedger"] == 500
    assert response.data["contractInteractions"] == 1
