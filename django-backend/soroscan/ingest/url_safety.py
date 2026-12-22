"""Guard against server-side request forgery (SSRF) for user-supplied URLs.

Webhook targets and alert destinations are chosen by users, and the server
sends requests to them. Without checks a user could point one at an address
only the server can reach (``http://169.254.169.254/`` cloud metadata,
``http://redis:6379``, ``http://localhost:8000/admin/``) and read or trigger
internal services.

``check_outbound_url`` is used in two places:

* at save time (serializers) so bad targets are rejected with a clear error;
* right before every outbound request, because DNS can change after saving
  (DNS rebinding) and a stored URL may predate this check.

``UnsafeOutboundURL`` subclasses ``requests.exceptions.InvalidURL`` so every
existing ``except requests.RequestException`` handler treats an unsafe URL as
a failed delivery instead of crashing the task.

Settings
--------
``OUTBOUND_URL_ALLOW_PRIVATE`` (default: ``DEBUG``)
    Allow localhost / private addresses, for local development.
``OUTBOUND_URL_RESOLVE_DNS`` (default: ``True``)
    Resolve host names and reject any that point at a non-public address.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

import requests
from django.conf import settings

_ALLOWED_SCHEMES = {"http", "https"}
_INTERNAL_SUFFIXES = (".localhost", ".local", ".internal", ".localdomain", ".lan", ".home.arpa")


class UnsafeOutboundURL(requests.exceptions.InvalidURL):
    """Raised when a URL must not be requested by the server."""


def _allow_private() -> bool:
    return bool(getattr(settings, "OUTBOUND_URL_ALLOW_PRIVATE", getattr(settings, "DEBUG", False)))


def _resolve_dns() -> bool:
    return bool(getattr(settings, "OUTBOUND_URL_RESOLVE_DNS", True))


def _is_public(ip: ipaddress._BaseAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def check_outbound_url(url: str) -> str:
    """Return *url* if it is safe to request, otherwise raise ``UnsafeOutboundURL``."""
    if not isinstance(url, str) or not url.strip():
        raise UnsafeOutboundURL("URL is empty.")
    url = url.strip()
    try:
        parts = urlsplit(url)
        host = parts.hostname
        parts.port  # noqa: B018 - raises ValueError for a malformed port
    except ValueError as exc:
        raise UnsafeOutboundURL(f"Malformed URL: {exc}") from exc

    if parts.scheme.lower() not in _ALLOWED_SCHEMES:
        raise UnsafeOutboundURL("Only http and https URLs are allowed.")
    if not host:
        raise UnsafeOutboundURL("URL has no host.")
    if parts.username or parts.password:
        raise UnsafeOutboundURL("URLs must not contain credentials.")

    if _allow_private():
        return url

    host = host.rstrip(".").lower()
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None

    if literal is not None:
        if not _is_public(literal):
            raise UnsafeOutboundURL("URL points at a private or reserved address.")
        return url

    if host == "localhost" or host.endswith(_INTERNAL_SUFFIXES) or "." not in host:
        raise UnsafeOutboundURL("URL points at an internal host name.")

    if _resolve_dns():
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise UnsafeOutboundURL(f"Host name does not resolve: {host}") from exc
        for info in infos:
            address = info[4][0].split("%", 1)[0]
            if not _is_public(ipaddress.ip_address(address)):
                raise UnsafeOutboundURL("Host name resolves to a private or reserved address.")
    return url
