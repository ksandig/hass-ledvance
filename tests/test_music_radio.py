"""Radio Browser transport and directory validation with no external requests."""
import json
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.hass_ledvance import music_radio as radio
from custom_components.hass_ledvance.music_stream_policy import StreamTarget

UID = "12345678-1234-4321-9abc-123456789abc"
URL = "https://radio.example.org/live"
ROW = {"stationuuid": UID, "name": "Jazz", "url": URL, "url_resolved": URL + "2"}
TARGET = StreamTarget(radio._API + "search", "de1.api.radio-browser.info", 443, ("8.8.8.8",))


class Response:
    def __init__(self, data, status=200, encoding="identity", media="application/json"):
        self.status = status
        self.content_type = media
        self.headers = {"Content-Encoding": encoding}
        self.data = data
        self.content = self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def iter_chunked(self, size):
        for pos in range(0, len(self.data), size):
            yield self.data[pos:pos + size]


async def test_search_filters_deduplicates_and_skips_invalid_rows():
    rows = [None, dict(ROW, stationuuid="bad"), dict(ROW, lastcheckok=0),
            dict(ROW, url_resolved="http://127.0.0.1/"), ROW, ROW]
    with patch.object(radio, "resolve_stream", AsyncMock(return_value=TARGET)), patch(
        "aiohttp.ClientSession.get", return_value=Response(json.dumps(rows).encode())
    ) as get:
        results = await radio.search(name="Jazz & Blues", country="de", tag="jazz",
                                     language="german", limit=10, offset=10)
        assert results == (radio.RadioStation(UID, "Jazz", URL + "2"),)
        get.assert_called_once_with(TARGET.url, allow_redirects=False, params={
            "name": "Jazz & Blues", "countrycode": "DE", "tag": "jazz", "language": "german",
            "offset": "10", "limit": "10", "hidebroken": "true", "order": "clickcount", "reverse": "true",
        })


@pytest.mark.parametrize("kwargs", [
    {"name": "bad\nname"}, {"limit": 51}, {"limit": True}, {"offset": -1},
    {"country": "DEU"}, {"tag": 5}, {"language": "a" * 161},
])
async def test_invalid_queries_rejected_before_io(kwargs):
    with patch.object(radio, "_request", AsyncMock()) as request:
        with pytest.raises(ValueError):
            await radio.search(**kwargs)
        request.assert_not_awaited()


async def test_exact_lookup_only():
    other = dict(ROW, stationuuid=UID.replace("1234", "5678"))
    with patch.object(radio, "_request", AsyncMock(side_effect=[
        [other, dict(ROW, url_resolved="")], [other], [],
    ])) as request:
        assert (await radio.lookup(UID.upper())).url == URL
        request.assert_awaited_once_with("byuuid/" + UID, {})
        for _ in range(2):
            with pytest.raises(radio.DirectoryUnavailable):
                await radio.lookup(UID)
        with pytest.raises(ValueError):
            await radio.lookup("../search")
        assert request.await_count == 3


@pytest.mark.parametrize("response", [
    Response(b"[]", status=302), Response(b"[]", status=500), Response(b"[]", encoding="gzip"),
    Response(b"[]", media="text/html"), Response(b"["), Response(b"{}"),
    Response(b" " * (radio._MAX_BYTES + 1)), Response(json.dumps([ROW] * 51).encode()),
])
async def test_invalid_directory_response(response):
    with patch.object(radio, "resolve_stream", AsyncMock(return_value=TARGET)), patch(
        "aiohttp.ClientSession.get", return_value=response
    ):
        with pytest.raises(radio.DirectoryUnavailable):
            await radio.search()


async def test_dns_failure_does_not_expose_query():
    with patch.object(radio, "resolve_stream", AsyncMock(side_effect=OSError("private"))), patch(
        "aiohttp.ClientSession.get"
    ) as get:
        with pytest.raises(radio.DirectoryUnavailable) as err:
            await radio.search(name="private")
        assert "private" not in str(err.value)
        get.assert_not_called()
