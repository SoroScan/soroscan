"""
Live integration tests for the SoroScan Python SDK (issue #1285).

These tests run against a real backend and are skipped unless the
``SOROSCAN_INTEGRATION_TEST_URL`` environment variable is set.

Usage
-----
    export SOROSCAN_INTEGRATION_TEST_URL=http://localhost:8000
    export SOROSCAN_INTEGRATION_API_KEY=your-api-key-here
    pytest sdk/python/tests/test_live_integration.py -v

For CI the backend is started by the ``sdk-integration-tests`` workflow.

Test coverage
-------------
- Authentication (valid key, invalid key, no key)
- GET /api/ingest/contracts/ — pagination and filters
- GET /api/ingest/contracts/<contract id>/ — detail, stats, health; not found
- GET /api/ingest/events/ — pagination, type filter, ledger range
- Webhooks — CRUD lifecycle (webhooks belong to a seeded contract)
- Error types — confirm SDK raises correct subclass per HTTP code
"""

from __future__ import annotations

import os
import time

import pytest

# ---------------------------------------------------------------------------
# Skip guard — every test is skipped unless a live backend is configured
# ---------------------------------------------------------------------------

LIVE_BASE_URL: str | None = os.getenv("SOROSCAN_INTEGRATION_TEST_URL")
LIVE_API_KEY: str | None = os.getenv("SOROSCAN_INTEGRATION_API_KEY")

pytestmark = pytest.mark.skipif(
    not LIVE_BASE_URL,
    reason=(
        "Set SOROSCAN_INTEGRATION_TEST_URL to run live integration tests. "
        "Optionally set SOROSCAN_INTEGRATION_API_KEY."
    ),
)

# ---------------------------------------------------------------------------
# Imports (deferred until environment is confirmed)
# ---------------------------------------------------------------------------

from soroscan import SoroScanClient  # noqa: E402 — must be after env check
from soroscan.exceptions import (  # noqa: E402
    SoroScanAuthenticationError,
    SoroScanAuthorizationError,
    SoroScanAuthError,
    SoroScanNotFoundError,
    SoroScanValidationError,
    SoroScanError,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_client(api_key: str | None = ...) -> SoroScanClient:  # type: ignore[assignment]
    """Create a client pointed at the live backend."""
    effective_key = LIVE_API_KEY if api_key is ... else api_key
    return SoroScanClient(
        base_url=LIVE_BASE_URL,  # type: ignore[arg-type]
        api_key=effective_key,
        timeout=30.0,
    )


def unique_contract_id() -> str:
    """Generate a contract ID that is almost certainly not in the DB."""
    rand = hex(int(time.time() * 1_000_000))[2:].upper().zfill(12)
    return f"CTEST{rand}{'0' * 44}"[:56]


#: Contract the CI workflow seeds for the integration user.
INTEGRATION_CONTRACT_ID = os.getenv(
    "SOROSCAN_INTEGRATION_CONTRACT_ID", "C" + "I" * 55
)


def unique_webhook_url() -> str:
    rand = hex(int(time.time() * 1_000_000))[2:]
    return f"https://integration-test.example.com/hook/{rand}"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def client() -> SoroScanClient:
    return make_client()


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

class TestAuthentication:
    def test_invalid_api_key_raises_authentication_error(self):
        with pytest.raises(SoroScanAuthenticationError):
            make_client(api_key="totally-invalid-key-xyz").get_contracts()

    def test_invalid_api_key_is_also_auth_error(self):
        """Callers can catch the broader SoroScanAuthError base class."""
        with pytest.raises(SoroScanAuthError):
            make_client(api_key="totally-invalid-key-xyz").get_contracts()

    def test_no_api_key_is_rejected_not_a_network_error(self):
        with pytest.raises((SoroScanAuthenticationError, SoroScanAuthorizationError)):
            make_client(api_key=None).get_contracts()

    def test_valid_credentials_allow_queries(self, client: SoroScanClient):
        assert client.get_events(page_size=1).count >= 0


# ---------------------------------------------------------------------------
# Contracts
# ---------------------------------------------------------------------------

class TestContracts:
    def test_get_contracts_returns_paginated_response(self, client: SoroScanClient):
        result = client.get_contracts(page=1, page_size=5)
        assert result.count >= 1
        assert len(result.results) <= 5
        assert INTEGRATION_CONTRACT_ID in {c.contract_id for c in result.results} or result.next

    def test_get_contracts_page_size_respected(self, client: SoroScanClient):
        assert len(client.get_contracts(page=1, page_size=1).results) <= 1

    def test_get_contracts_is_active_filter(self, client: SoroScanClient):
        result = client.get_contracts(is_active=True, page_size=10)
        assert all(c.is_active for c in result.results)

    def test_get_contract_by_contract_id(self, client: SoroScanClient):
        contract = client.get_contract(INTEGRATION_CONTRACT_ID)
        assert contract.contract_id == INTEGRATION_CONTRACT_ID

    def test_contract_stats_and_health(self, client: SoroScanClient):
        assert client.get_contract_stats(INTEGRATION_CONTRACT_ID).contract_id == INTEGRATION_CONTRACT_ID
        assert client.get_contract_health(INTEGRATION_CONTRACT_ID).contract_id == INTEGRATION_CONTRACT_ID

    def test_get_contract_not_found_raises_not_found_error(self, client: SoroScanClient):
        with pytest.raises(SoroScanNotFoundError):
            client.get_contract(unique_contract_id())


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

class TestEvents:
    def test_get_events_returns_paginated_response(self, client: SoroScanClient):
        result = client.get_events(page=1, page_size=5)
        assert result.count >= 0
        assert len(result.results) <= 5

    def test_get_events_event_type_filter(self, client: SoroScanClient):
        result = client.get_events(event_type="transfer", page_size=5)
        assert all(e.event_type == "transfer" for e in result.results)

    def test_get_events_nonexistent_contract_returns_empty(self, client: SoroScanClient):
        result = client.get_events(contract_id=unique_contract_id(), page_size=5)
        assert result.count == 0
        assert result.results == []

    def test_get_events_ledger_range_filter(self, client: SoroScanClient):
        result = client.get_events(ledger_min=1, ledger_max=9_999_999, page_size=5)
        assert all(1 <= e.ledger <= 9_999_999 for e in result.results)

    def test_get_events_by_contracts(self, client: SoroScanClient):
        result = client.get_events_by_contracts([INTEGRATION_CONTRACT_ID], page_size=5)
        assert result.count >= 0


# ---------------------------------------------------------------------------
# Webhooks
# ---------------------------------------------------------------------------

class TestWebhooks:
    def test_webhook_crud_lifecycle(self, client: SoroScanClient):
        contract = client.get_contract(INTEGRATION_CONTRACT_ID)
        url = unique_webhook_url()
        webhook = client.create_webhook(
            contract_id=contract.id, target_url=url, event_type="transfer"
        )
        try:
            assert webhook.target_url == url
            assert client.get_webhook(webhook.id).id == webhook.id
            assert webhook.id in {w.id for w in client.get_webhooks().results}

            updated = client.update_webhook(webhook.id, is_active=False)
            assert updated.is_active is False
        finally:
            client.delete_webhook(webhook.id)

        with pytest.raises(SoroScanNotFoundError):
            client.get_webhook(webhook.id)

    def test_delete_nonexistent_webhook_raises_not_found(self, client: SoroScanClient):
        with pytest.raises(SoroScanNotFoundError):
            client.delete_webhook(99_999_999)


# ---------------------------------------------------------------------------
# Error type mapping (issue #1284)
# ---------------------------------------------------------------------------

class TestErrorTypeMapping:
    """Confirm the client raises the correct exception subclass for each HTTP code."""

    def test_401_raises_authentication_error(self):
        with pytest.raises(SoroScanAuthenticationError):
            make_client(api_key="bad-key").get_contracts()

    def test_404_raises_not_found_error(self, client: SoroScanClient):
        with pytest.raises(SoroScanNotFoundError):
            client.get_contract(unique_contract_id())

    def test_400_raises_validation_error_on_bad_input(self, client: SoroScanClient):
        """Sending an obviously invalid contract ID should yield a validation error."""
        with pytest.raises((SoroScanValidationError, SoroScanNotFoundError)):
            # An empty string is invalid input — backend should return 400 or 404
            client.get_contract("")

    def test_network_error_raises_soroscan_error(self):
        """Unreachable host raises a typed SDK error, not a raw httpx error."""
        from soroscan.exceptions import SoroScanConnectionError  # noqa: PLC0415
        dead_client = SoroScanClient(
            base_url="http://127.0.0.1:19999",  # Nothing listening here
            api_key="any",
            timeout=2.0,
        )
        with pytest.raises((SoroScanConnectionError, SoroScanError)):
            dead_client.get_contracts()
