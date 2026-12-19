"""API keys work as ``Authorization: ApiKey`` and ``Authorization: Bearer``; JWTs keep working."""

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from soroscan.authentication import extract_api_key, looks_like_jwt
from soroscan.ingest.models import APIKey

from .factories import UserFactory

URL_NAME = "apikey-list"  # authenticated endpoint that lists the caller's keys


@pytest.fixture
def user():
    return UserFactory()


@pytest.fixture
def api_key(user):
    return APIKey.objects.create(user=user, name="sdk", is_active=True)


def _get(**headers):
    return APIClient().get(reverse(URL_NAME), **headers)


class TestHeaderParsing:
    @pytest.mark.parametrize(
        "header,expected",
        [
            ("ApiKey abc123", "abc123"),
            ("apikey abc123", "abc123"),
            ("Bearer abc123", "abc123"),
            ("Bearer a.b.c", None),  # a JWT, not an API key
            ("Basic abc123", None),
            ("Bearer", None),
            ("ApiKey ", None),
            ("", None),
        ],
    )
    def test_extract_api_key(self, header, expected):
        assert extract_api_key(header) == expected

    def test_looks_like_jwt(self):
        assert looks_like_jwt("aaa.bbb.ccc")
        assert not looks_like_jwt("sk_live_abc")


@pytest.mark.django_db
class TestAuthentication:
    def test_apikey_scheme_authenticates(self, api_key):
        assert _get(HTTP_AUTHORIZATION=f"ApiKey {api_key.key}").status_code == status.HTTP_200_OK

    def test_bearer_scheme_authenticates_with_an_api_key(self, api_key):
        assert _get(HTTP_AUTHORIZATION=f"Bearer {api_key.key}").status_code == status.HTTP_200_OK

    def test_unknown_bearer_api_key_is_401_not_a_jwt_error(self):
        response = _get(HTTP_AUTHORIZATION="Bearer not-a-real-key")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert "API Key" in str(response.data["detail"])

    def test_revoked_key_is_401(self, api_key):
        api_key.is_active = False
        api_key.save()
        assert _get(HTTP_AUTHORIZATION=f"Bearer {api_key.key}").status_code == status.HTTP_401_UNAUTHORIZED

    def test_a_real_jwt_still_authenticates(self, user):
        token = AccessToken.for_user(user)
        assert _get(HTTP_AUTHORIZATION=f"Bearer {token}").status_code == status.HTTP_200_OK

    def test_a_bad_jwt_is_still_rejected(self):
        response = _get(HTTP_AUTHORIZATION="Bearer aaa.bbb.ccc")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_query_string_keys_no_longer_authenticate(self, api_key):
        response = APIClient().get(reverse(URL_NAME) + f"?api_key={api_key.key}")
        assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)

    def test_missing_credentials_are_rejected(self):
        assert _get().status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)


@pytest.mark.django_db
def test_throttle_recognises_a_bearer_api_key(api_key):
    from rest_framework.test import APIRequestFactory

    from soroscan.throttles import APIKeyThrottle

    request = APIRequestFactory().get("/", HTTP_AUTHORIZATION=f"Bearer {api_key.key}")
    assert APIKeyThrottle().get_ident(request) == api_key.key
