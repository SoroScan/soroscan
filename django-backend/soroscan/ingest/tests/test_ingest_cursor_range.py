import pytest
from soroscan.ingest.tasks import _oldest_retained_ledger


def test_parses_rpc_ledger_range_error():
    exc = Exception("startLedger must be within the ledger range: 6181264 - 6302223")
    assert _oldest_retained_ledger(exc) == 6181264


def test_unrelated_error_is_not_a_range_error():
    assert _oldest_retained_ledger(Exception("connection reset")) is None


def test_cursor_ledger_decodes_toid():
    from soroscan.ingest.tasks import _cursor_ledger

    assert _cursor_ledger("0026592290013183999-4294967295") == 6191499
    assert _cursor_ledger(None) is None
    assert _cursor_ledger("garbage") is None


@pytest.mark.django_db
def test_ingest_follows_rpc_cursor_through_empty_windows():
    from types import SimpleNamespace
    from unittest.mock import MagicMock, patch

    from soroscan.ingest.models import IndexerState
    from soroscan.ingest.tasks import ingest_latest_events
    from soroscan.ingest.tests.factories import TrackedContractFactory

    TrackedContractFactory()
    IndexerState.objects.update_or_create(key="horizon_cursor", defaults={"value": "10"})

    def window(ledger):
        return f"{ledger << 32}-4294967295"

    pages = [
        SimpleNamespace(events=[], latest_ledger=30000, cursor=window(10000)),
        SimpleNamespace(events=[], latest_ledger=30000, cursor=window(20000)),
        SimpleNamespace(events=[], latest_ledger=30000, cursor=window(30000)),
    ]
    server = MagicMock()
    server.get_events.side_effect = pages

    with patch("soroscan.ingest.tasks.SorobanServer", return_value=server):
        ingest_latest_events()

    assert server.get_events.call_count == 3
    assert "cursor" in server.get_events.call_args_list[1].kwargs
    assert IndexerState.objects.get(key="horizon_cursor").value == "30000"
