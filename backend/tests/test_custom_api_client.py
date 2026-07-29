from __future__ import annotations

import socket

import pytest

from app.services import custom_api_client


def test_request_url_keeps_endpoint_on_configured_host():
    assert (
        custom_api_client.build_request_url(
            "https://api.example.com/v1",
            "/orders",
        )
        == "https://api.example.com/v1/orders"
    )


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/api",
        "http://127.0.0.1/api",
        "http://169.254.169.254/latest/meta-data",
        "http://user:password@example.com/api",
    ],
)
def test_private_and_credentialed_targets_are_rejected(url):
    with pytest.raises(ValueError):
        custom_api_client._assert_public_target(url)


def test_dns_resolving_to_private_address_is_rejected(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 443))
        ],
    )
    with pytest.raises(ValueError):
        custom_api_client._assert_public_target("https://api.example.com/orders")
