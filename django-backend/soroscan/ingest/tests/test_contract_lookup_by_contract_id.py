"""Contracts can be addressed by numeric id or by contract ID."""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from soroscan.ingest.tests.factories import TrackedContractFactory


@pytest.fixture
def client(db):
    user = get_user_model().objects.create_user(username="lookup", password="x")
    api = APIClient()
    api.force_authenticate(user)
    api.user = user
    return api


@pytest.mark.django_db
@pytest.mark.parametrize("suffix", ["", "stats/", "events/"])
def test_numeric_id_and_contract_id_resolve_the_same_contract(client, suffix):
    contract = TrackedContractFactory(owner=client.user)
    by_pk = client.get(f"/api/ingest/contracts/{contract.pk}/{suffix}")
    by_cid = client.get(f"/api/ingest/contracts/{contract.contract_id}/{suffix}")
    assert by_pk.status_code == 200
    assert by_cid.status_code == 200
    assert by_pk.json() == by_cid.json()


@pytest.mark.django_db
def test_unknown_keys_are_404(client):
    assert client.get("/api/ingest/contracts/99999999/").status_code == 404
    assert client.get("/api/ingest/contracts/C" + "Z" * 55 + "/").status_code == 404


@pytest.mark.django_db
def test_update_by_contract_id(client):
    contract = TrackedContractFactory(owner=client.user)
    response = client.patch(
        f"/api/ingest/contracts/{contract.contract_id}/",
        {"name": "renamed"},
        format="json",
    )
    assert response.status_code == 200
    contract.refresh_from_db()
    assert contract.name == "renamed"
