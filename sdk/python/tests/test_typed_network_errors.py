"""Network failures surface as typed SDK errors from every client method."""

import httpx
import pytest

from soroscan import AsyncSoroScanClient, SoroScanClient
from soroscan.exceptions import SoroScanConnectionError, SoroScanTimeoutError

BASE = "https://api.example.test"


def _refuse(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused", request=request)


def _slow(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("slow", request=request)


def _client(handler, cls=SoroScanClient, **kwargs):
    client = cls(base_url=BASE, api_key="k", max_retries=0, **kwargs)
    client._client = (httpx.AsyncClient if cls is AsyncSoroScanClient else httpx.Client)(
        transport=httpx.MockTransport(handler)
    )
    return client


@pytest.mark.parametrize(
    "call",
    [
        lambda c: c.get_contracts(),
        lambda c: c.get_contract("C" + "A" * 55),
        lambda c: c.get_events(),
        lambda c: c.get_webhooks(),
        lambda c: c.delete_webhook(1),
    ],
)
def test_connection_error_is_typed(call):
    with pytest.raises(SoroScanConnectionError):
        call(_client(_refuse))


def test_timeout_is_typed():
    with pytest.raises(SoroScanTimeoutError):
        _client(_slow).get_contracts()


@pytest.mark.asyncio
async def test_async_connection_error_is_typed():
    client = _client(_refuse, AsyncSoroScanClient)
    with pytest.raises(SoroScanConnectionError):
        await client.get_contracts()
