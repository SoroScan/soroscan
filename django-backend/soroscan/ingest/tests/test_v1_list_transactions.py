"""Tests for ``GET /v1/transactions`` (issue #2240)."""
import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

from soroscan.ingest.tests.factories import ContractEventFactory, TrackedContractFactory


@pytest.fixture
def anon():
    return APIClient()


@pytest.mark.django_db
class TestListTransactions:
    url = reverse("v1-transactions")

    def _event(self, *, tx_hash, ledger, contract=None, event_index=0):
        return ContractEventFactory(
            tx_hash=tx_hash,
            ledger=ledger,
            event_index=event_index,
            contract=contract or TrackedContractFactory(),
        )

    def test_groups_events_by_tx_hash_newest_first(self, anon):
        contract_a = TrackedContractFactory()
        contract_b = TrackedContractFactory()
        older = self._event(tx_hash="aa" * 32, ledger=100, contract=contract_a, event_index=0)
        self._event(tx_hash="aa" * 32, ledger=100, contract=contract_b, event_index=1)
        newer = self._event(tx_hash="bb" * 32, ledger=200, contract=contract_a, event_index=0)

        response = anon.get(self.url)

        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"items", "pageInfo", "totalCount"}
        assert body["totalCount"] == 2
        assert [item["hash"] for item in body["items"]] == [
            newer.tx_hash,
            older.tx_hash,
        ]
        newest = body["items"][0]
        assert newest["ledger"] == 200
        assert newest["status"] == "success"
        assert newest["contractIds"] == [contract_a.contract_id]
        assert newest["eventCount"] == 1
        grouped = body["items"][1]
        assert grouped["eventCount"] == 2
        assert set(grouped["contractIds"]) == {
            contract_a.contract_id,
            contract_b.contract_id,
        }

    def test_cursor_pagination(self, anon):
        for index in range(5):
            self._event(tx_hash=f"{index:064x}", ledger=1000 + index)

        response = anon.get(self.url, {"first": 2})
        assert response.status_code == 200
        first = response.json()
        assert first["totalCount"] == 5
        assert len(first["items"]) == 2
        assert first["pageInfo"]["hasNextPage"] is True
        assert first["pageInfo"]["hasPreviousPage"] is False
        assert first["pageInfo"]["startCursor"]
        assert first["pageInfo"]["endCursor"]

        response = anon.get(
            self.url,
            {"first": 2, "after": first["pageInfo"]["endCursor"]},
        )
        second = response.json()
        assert len(second["items"]) == 2
        assert second["pageInfo"]["hasPreviousPage"] is True
        assert second["pageInfo"]["hasNextPage"] is True
        seen = [item["hash"] for item in first["items"] + second["items"]]
        assert len(set(seen)) == 4

        response = anon.get(
            self.url,
            {"first": 2, "before": second["pageInfo"]["startCursor"]},
        )
        # ``before`` returns items newer than the cursor, matching /v1/events.
        assert [item["hash"] for item in response.json()["items"]] == [
            item["hash"] for item in first["items"]
        ]

    def test_filters_by_contract_and_ledger(self, anon):
        contract_a = TrackedContractFactory()
        contract_b = TrackedContractFactory()
        a_tx = self._event(tx_hash="11" * 32, ledger=150, contract=contract_a)
        self._event(tx_hash="22" * 32, ledger=150, contract=contract_b)
        self._event(tx_hash="33" * 32, ledger=250, contract=contract_a)

        by_contract = anon.get(self.url, {"contractId": contract_a.contract_id}).json()
        assert [item["hash"] for item in by_contract["items"]] == [
            "33" * 32,
            a_tx.tx_hash,
        ]
        assert by_contract["totalCount"] == 2

        by_ledger = anon.get(self.url, {"ledger": 150}).json()
        assert {item["hash"] for item in by_ledger["items"]} == {
            a_tx.tx_hash,
            "22" * 32,
        }

        both = anon.get(
            self.url,
            {"contractId": contract_a.contract_id, "ledger": 150},
        ).json()
        assert [item["hash"] for item in both["items"]] == [a_tx.tx_hash]

    def test_empty_result(self, anon):
        response = anon.get(self.url)

        assert response.status_code == 200
        assert response.json() == {
            "items": [],
            "pageInfo": {
                "hasNextPage": False,
                "hasPreviousPage": False,
                "startCursor": None,
                "endCursor": None,
            },
            "totalCount": 0,
        }

    def test_invalid_filters_and_cursor_return_400(self, anon):
        assert anon.get(self.url, {"ledger": "abc"}).status_code == 400
        assert anon.get(self.url, {"ledger": "-1"}).status_code == 400
        assert anon.get(self.url, {"first": "abc"}).status_code == 400
        bad_cursor = anon.get(self.url, {"after": "not-a-cursor"})
        assert bad_cursor.status_code == 400
        assert bad_cursor.data == {"error": "Invalid after cursor"}

    def test_query_count_is_constant(self, anon):
        for index in range(5):
            self._event(tx_hash=f"{index:064x}", ledger=2000 + index)

        with CaptureQueriesContext(connection) as one_item_queries:
            anon.get(self.url, {"first": 1})
        with CaptureQueriesContext(connection) as five_item_queries:
            anon.get(self.url, {"first": 5})

        assert len(one_item_queries) == len(five_item_queries)
