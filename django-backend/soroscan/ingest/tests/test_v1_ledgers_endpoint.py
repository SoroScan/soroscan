"""Tests for GET /v1/ledgers."""

from datetime import datetime, timezone

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from soroscan.ingest.tests.factories import ContractEventFactory


@pytest.fixture
def api_client():
    return APIClient()


def ledgers_url():
    return reverse("v1-ledgers")


@pytest.mark.django_db
def test_ledgers_are_grouped_newest_first(api_client, django_assert_max_num_queries):
    ContractEventFactory(
        ledger=100,
        timestamp=datetime(2025, 1, 1, tzinfo=timezone.utc),
        tx_hash="a" * 64,
    )
    ContractEventFactory(
        ledger=100,
        timestamp=datetime(2025, 1, 2, tzinfo=timezone.utc),
        tx_hash="b" * 64,
    )
    ContractEventFactory(
        ledger=200,
        timestamp=datetime(2025, 2, 1, tzinfo=timezone.utc),
        tx_hash="c" * 64,
    )

    with django_assert_max_num_queries(2):
        response = api_client.get(ledgers_url(), {"first": 10})

    assert response.status_code == status.HTTP_200_OK
    assert response.data["totalCount"] == 2
    assert [item["sequence"] for item in response.data["items"]] == [200, 100]
    assert response.data["items"][0] == {
        "sequence": 200,
        "hash": "",
        "closedAt": "2025-02-01T00:00:00Z",
        "eventCount": 1,
        "transactionCount": 1,
        "operationCount": 0,
        "totalFees": "",
        "baseFee": 0,
        "baseReserve": 0,
    }
    assert response.data["items"][1]["eventCount"] == 2
    assert response.data["items"][1]["transactionCount"] == 2
    assert response.data["pageInfo"]["startCursor"] == "200"
    assert response.data["pageInfo"]["endCursor"] == "100"


@pytest.mark.django_db
def test_ledgers_pagination_and_range_filters(api_client):
    for ledger in (100, 150, 200, 250):
        ContractEventFactory(ledger=ledger)

    first_page = api_client.get(
        ledgers_url(),
        {"first": 2, "fromLedger": 150, "toLedger": 250},
    )
    assert first_page.status_code == status.HTTP_200_OK
    assert [item["sequence"] for item in first_page.data["items"]] == [250, 200]
    assert first_page.data["totalCount"] == 3
    assert first_page.data["pageInfo"]["hasNextPage"] is True

    second_page = api_client.get(
        ledgers_url(),
        {
            "first": 2,
            "after": first_page.data["pageInfo"]["endCursor"],
            "fromLedger": 150,
            "toLedger": 250,
        },
    )
    assert second_page.status_code == status.HTTP_200_OK
    assert [item["sequence"] for item in second_page.data["items"]] == [150]
    assert second_page.data["pageInfo"]["hasNextPage"] is False
    assert second_page.data["pageInfo"]["hasPreviousPage"] is True


@pytest.mark.django_db
def test_ledgers_empty_result(api_client):
    response = api_client.get(
        ledgers_url(),
        {"fromLedger": 500, "toLedger": 600},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {
        "items": [],
        "pageInfo": {
            "hasNextPage": False,
            "hasPreviousPage": False,
            "startCursor": None,
            "endCursor": None,
        },
        "totalCount": 0,
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    "params",
    [
        {"first": "bad"},
        {"after": "bad"},
        {"fromLedger": -1},
        {"toLedger": "bad"},
        {"fromLedger": 300, "toLedger": 200},
    ],
)
def test_ledgers_invalid_filters_return_400(api_client, params):
    response = api_client.get(ledgers_url(), params)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data["code"] == "INVALID_ARGUMENT"
