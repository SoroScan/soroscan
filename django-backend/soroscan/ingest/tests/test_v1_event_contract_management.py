import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework.settings import api_settings
from rest_framework.test import APIClient
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle

from soroscan.ingest.models import APIKey, TrackedContract
from soroscan.ingest.tests.factories import ContractEventFactory, TrackedContractFactory

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def owner(db):
    return User.objects.create_user(username="v1-contract-owner", password="x")


@pytest.fixture
def authenticated_client(owner):
    client = APIClient()
    client.force_authenticate(owner)
    return client


@pytest.mark.django_db
class TestGetEvent:
    def test_returns_event_in_list_item_shape(self, api_client):
        event = ContractEventFactory()
        item = api_client.get(reverse("v1-events")).json()["items"][0]

        response = api_client.get(reverse("v1-event-detail", args=[event.id]))

        assert response.status_code == 200
        assert response.json() == item

    @pytest.mark.parametrize("event_id", ["missing", "999999999"])
    def test_unknown_or_non_numeric_id_is_not_found(self, api_client, event_id):
        response = api_client.get(reverse("v1-event-detail", args=[event_id]))

        assert response.status_code == 404
        assert response.json()["code"] == "NOT_FOUND"
        assert response.json()["message"] == "Event not found"


@pytest.mark.django_db
class TestV1ContractMutations:
    @staticmethod
    def _payload(contract_id=None):
        return {
            "contractId": contract_id or ("C" + "A" * 55),
            "name": "New tracked contract",
            "network": "testnet",
            "contractType": "token",
        }

    def test_create_requires_authentication_and_reuses_serializer_validation(
        self, api_client, owner
    ):
        url = reverse("v1-contracts")
        assert api_client.post(url, self._payload(), format="json").status_code == 401

        client = APIClient()
        client.force_authenticate(owner)
        invalid = client.post(url, self._payload("not-a-contract"), format="json")
        assert invalid.status_code == 400
        assert invalid.json()["code"] == "INVALID_ARGUMENT"

        created = client.post(url, self._payload(), format="json")
        assert created.status_code == 201
        assert created.json()["id"] == "C" + "A" * 55
        assert created.json()["network"] == "testnet"
        assert created.json()["type"] == "token"

        duplicate = client.post(url, self._payload(), format="json")
        assert duplicate.status_code == 400
        assert duplicate.json()["code"] == "INVALID_ARGUMENT"

    def test_update_and_delete_are_owner_scoped(
        self, api_client, owner, authenticated_client
    ):
        contract = TrackedContractFactory(owner=owner)
        foreign = TrackedContractFactory()
        url = reverse("v1-contract-detail", args=[contract.contract_id])
        foreign_url = reverse("v1-contract-detail", args=[foreign.contract_id])

        assert (
            api_client.patch(
                url, {"name": "Unauthenticated"}, format="json"
            ).status_code
            == 401
        )
        assert api_client.delete(url).status_code == 401
        changed = authenticated_client.patch(
            url, {"name": "Updated contract"}, format="json"
        )
        assert changed.status_code == 200
        assert changed.json()["label"] == "Updated contract"

        assert (
            authenticated_client.patch(
                foreign_url, {"name": "Not mine"}, format="json"
            ).status_code
            == 404
        )
        assert authenticated_client.delete(foreign_url).status_code == 404

        assert authenticated_client.delete(url).status_code == 204
        assert api_client.get(url).status_code == 404

    def test_staff_can_update_and_delete_another_owners_contract(self):
        staff = User.objects.create_user(
            username="v1-contract-staff", password="x", is_staff=True
        )
        contract = TrackedContractFactory()
        client = APIClient()
        client.force_authenticate(staff)
        url = reverse("v1-contract-detail", args=[contract.contract_id])

        assert (
            client.patch(url, {"name": "Staff update"}, format="json").status_code
            == 200
        )
        assert client.delete(url).status_code == 204


@pytest.mark.django_db
def test_list_contracts_query_count_does_not_grow_with_page_size(
    api_client, django_assert_num_queries
):
    counts = []
    for size in (1, 10, 50):
        TrackedContract.objects.all().delete()
        TrackedContractFactory.create_batch(size)
        with django_assert_num_queries(4) as captured:
            response = api_client.get(reverse("v1-contracts"), {"first": size})
        assert response.status_code == 200
        assert len(response.json()["items"]) == size
        counts.append(len(captured))

    assert counts == [4, 4, 4]


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
@pytest.mark.parametrize("url_name", ["v1-events", "v1-contracts"])
@pytest.mark.parametrize("caller", ["anonymous", "api_key"])
def test_v1_list_endpoints_return_429_after_limit(
    url_name, caller, owner, settings, monkeypatch
):
    rest_framework_settings = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": {
            **settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],
            "anon": "1/hour",
            "user": "1/hour",
        },
    }
    with override_settings(REST_FRAMEWORK=rest_framework_settings):
        api_settings.reload()
        monkeypatch.setattr(
            AnonRateThrottle,
            "THROTTLE_RATES",
            rest_framework_settings["DEFAULT_THROTTLE_RATES"],
        )
        monkeypatch.setattr(
            UserRateThrottle,
            "THROTTLE_RATES",
            rest_framework_settings["DEFAULT_THROTTLE_RATES"],
        )
        client = APIClient()
        headers = {}
        if caller == "api_key":
            key = APIKey.objects.create(
                user=owner, name="v1 throttle test", quota_per_hour=1
            )
            headers["HTTP_AUTHORIZATION"] = f"ApiKey {key.key}"

        url = reverse(url_name)
        assert client.get(url, **headers).status_code == 200
        limited = client.get(url, **headers)
    api_settings.reload()

    assert limited.status_code == 429
    assert limited.headers.get("Retry-After")
    assert "detail" in limited.json()


@pytest.mark.django_db
@pytest.mark.parametrize("url_name", ["v1-events", "v1-contracts"])
def test_invalid_api_key_is_401_not_rate_limited(
    api_client, settings, monkeypatch, url_name
):
    rest_framework_settings = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": {
            **settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],
            "anon": "1/hour",
        },
    }
    with override_settings(REST_FRAMEWORK=rest_framework_settings):
        api_settings.reload()
        monkeypatch.setattr(
            AnonRateThrottle,
            "THROTTLE_RATES",
            rest_framework_settings["DEFAULT_THROTTLE_RATES"],
        )
        url = reverse(url_name)
        for _ in range(2):
            response = api_client.get(url, HTTP_AUTHORIZATION="ApiKey invalid-key")
            assert response.status_code == 401
    api_settings.reload()
