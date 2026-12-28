import json

import pytest
from django.test import RequestFactory, override_settings

from soroscan.middleware import RequestBodySizeMiddleware


BODY_METHODS = ("POST", "PUT", "PATCH", "DELETE")


@pytest.fixture
def middleware():
    return RequestBodySizeMiddleware(get_response=lambda request: None)


def make_request(factory, method, content_length):
    request = factory.generic(method, "/", data=b"x" * content_length)
    request.META["CONTENT_LENGTH"] = str(content_length)
    return request


@pytest.mark.parametrize("method", BODY_METHODS)
@override_settings(MAX_REQUEST_BODY_SIZE=10)
def test_body_methods_over_limit_return_413(middleware, method):
    request = make_request(RequestFactory(), method, 11)

    response = middleware.process_request(request)

    assert response.status_code == 413
    assert json.loads(response.content) == {
        "error": "Payload Too Large",
        "limit": 10,
    }


@pytest.mark.parametrize("method", BODY_METHODS)
@pytest.mark.parametrize("content_length", [10, 5])
@override_settings(MAX_REQUEST_BODY_SIZE=10)
def test_body_methods_at_or_under_limit_are_allowed(
    middleware, method, content_length
):
    request = make_request(RequestFactory(), method, content_length)

    assert middleware.process_request(request) is None


def test_get_is_not_blocked_by_large_content_length(middleware):
    request = RequestFactory().get("/")
    request.META["CONTENT_LENGTH"] = "11"

    assert middleware.process_request(request) is None


@pytest.mark.parametrize("content_length", ["invalid", "", "-1", "1.5"])
def test_malformed_content_length_returns_400(middleware, content_length):
    request = RequestFactory().post("/")
    request.META["CONTENT_LENGTH"] = content_length

    response = middleware.process_request(request)

    assert response.status_code == 400
    assert json.loads(response.content) == {"error": "Invalid Content-Length"}


@override_settings(MAX_REQUEST_BODY_SIZE=20)
def test_custom_max_request_body_size_is_honoured(middleware):
    request = make_request(RequestFactory(), "PUT", 21)

    response = middleware.process_request(request)

    assert response.status_code == 413
    assert json.loads(response.content) == {
        "error": "Payload Too Large",
        "limit": 20,
    }
