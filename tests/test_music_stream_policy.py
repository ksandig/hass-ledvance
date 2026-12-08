"""Offline stream admission tests; no actual public DNS or sockets."""
from unittest.mock import AsyncMock, patch
import socket
import pytest

from custom_components.hass_ledvance.music_stream_policy import (
    parse_stream_url, public_addresses, resolve_stream,
)


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://example.org/a", "http://localhost/a",
    "http://127.0.0.1/a", "http://2130706433/a", "http://0x7f.0.0.1/a",
    "http://[::1]/a", "http://a.local/a", "http://a.internal/a",
    "https://user:pass@example.org/a", "http://example.org:8080/a",
    "https://example.org/a#fragment", "http://example.org\\@evil.org/a",
    "http://example.org/%0a\n", "http://example.org./a",
])
def test_url_rejected(url):
    with pytest.raises(ValueError):
        parse_stream_url(url)


@pytest.mark.parametrize("address", [
    "127.0.0.1", "10.0.0.1", "169.254.169.254", "192.168.0.1",
    "100.64.0.1", "0.0.0.0", "224.0.0.1", "::1", "fe80::1",
    "fc00::1", "::ffff:8.8.8.8", "64:ff9b::808:808", "2002:0808:0808::1",
])
def test_mixed_dns_rejected(address):
    with pytest.raises(ValueError):
        public_addresses(["8.8.8.8", address])


@pytest.mark.asyncio
async def test_resolved_target_retains_hostname_and_validated_addresses():
    import asyncio

    dns = AsyncMock(return_value=[
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443)),
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2606:4700:4700::1111", 443, 0, 0)),
    ])
    with patch.object(asyncio.get_running_loop(), "getaddrinfo", dns):
        target = await resolve_stream("https://radio.example.org/live.mp3")
    assert target.host == "radio.example.org"
    assert target.port == 443
    assert target.addresses == ("2606:4700:4700::1111", "8.8.8.8")
    dns.assert_awaited_once_with(target.host, 443, type=socket.SOCK_STREAM)
