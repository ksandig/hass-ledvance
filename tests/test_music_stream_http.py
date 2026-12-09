"""Offline HTTP stream tests with fake responses and real pinned resolver."""
from contextlib import aclosing
from unittest.mock import AsyncMock, patch
import socket

import pytest

from custom_components.hass_ledvance.music_stream_policy import StreamTarget
from custom_components.hass_ledvance.music_stream_http import PinnedResolver, stream_bytes

URL = "https://radio.example.org/live"
TARGET = StreamTarget(URL, "radio.example.org", 443, ("8.8.8.8",))


@pytest.mark.asyncio
async def test_resolver_pins_address_and_rejects_other_authority():
    resolver = PinnedResolver(TARGET)
    result = await resolver.resolve(TARGET.host, 443, socket.AF_INET)
    assert result[0]["host"] == "8.8.8.8"
    assert result[0]["hostname"] == TARGET.host
    for host, port in [("other.example.org", 443), (TARGET.host, 80)]:
        with pytest.raises(OSError):
            await resolver.resolve(host, port)
    with pytest.raises(OSError):
        await resolver.resolve(TARGET.host, 443, socket.AF_INET6)


class Response:
    def __init__(self, status=200, headers=None, content_type="audio/mpeg"):
        self.status = status
        self.headers = headers or {}
        self.content_type = content_type
        self.content = self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def iter_chunked(self, size):
        assert size == 16384
        yield b"audio"
        yield b"data"


@pytest.mark.asyncio
@pytest.mark.parametrize("response,match", [
    (Response(302, {"Location": "http://radio.example.org/live"}), "downgrade"),
    (Response(302, {"Location": "http://127.0.0.1/"}), "hostname|addresses"),
    (Response(200, content_type="text/html"), "media type"),
    (Response(200, {"Content-Encoding": "gzip"}), "Encoded"),
    (Response(200, {"icy-metaint": "8192"}), "ICY"),
])
async def test_http_policy_rejects_response(response, match):
    with patch("custom_components.hass_ledvance.music_stream_http.resolve_stream",
               AsyncMock(return_value=TARGET)), patch(
        "aiohttp.ClientSession.get", return_value=response
    ):
        with pytest.raises(ValueError, match=match):
            async with aclosing(stream_bytes(URL)) as stream:
                await anext(stream)


@pytest.mark.asyncio
async def test_http_redirect_reauthorized_and_audio_streamed():
    second = StreamTarget("https://cdn.example.org/live", "cdn.example.org", 443, ("1.1.1.1",))
    resolve = AsyncMock(side_effect=[TARGET, second])
    with patch("custom_components.hass_ledvance.music_stream_http.resolve_stream", resolve), patch(
        "aiohttp.ClientSession.get", side_effect=[
            Response(302, {"Location": second.url}), Response()
        ]
    ) as get:
        assert [chunk async for chunk in stream_bytes(URL)] == [b"audio", b"data"]
    assert [call.args[0] for call in resolve.await_args_list] == [URL, second.url]
    assert all(call.kwargs == {"allow_redirects": False} for call in get.call_args_list)


@pytest.mark.asyncio
async def test_redirect_dns_failure_prevents_second_request():
    resolve = AsyncMock(side_effect=[TARGET, ValueError("Non-public stream destination")])
    with patch("custom_components.hass_ledvance.music_stream_http.resolve_stream", resolve), patch(
        "aiohttp.ClientSession.get", return_value=Response(302, {"Location": "https://other.example.org/live"})
    ) as get:
        with pytest.raises(ValueError, match="Non-public"):
            await anext(stream_bytes(URL))
    assert get.call_count == 1
