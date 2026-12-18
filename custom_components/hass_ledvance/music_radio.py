"""Explicit, read-only Radio Browser discovery for Music Studio."""
from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from uuid import UUID

import aiohttp

from .music_stream_http import PinnedResolver
from .music_stream_policy import parse_stream_url, resolve_stream

_API = "https://de1.api.radio-browser.info/json/stations/"
_MAX_BYTES = 512 * 1024


class DirectoryUnavailable(RuntimeError):
    """Directory request failed or no usable matching stream exists."""


def station_uuid(value: str) -> str:
    if not isinstance(value, str) or len(value) != 36:
        raise ValueError("Invalid station UUID")
    parsed = UUID(value)
    if not parsed.int or str(parsed) != value.lower():
        raise ValueError("Invalid station UUID")
    return str(parsed)


def label(value: str) -> str:
    if not isinstance(value, str) or not value.isprintable() or not 1 <= len(value.strip()) <= 160:
        raise ValueError("Invalid station text")
    return value.strip()


@dataclass(frozen=True, slots=True)
class RadioStation:
    uuid: str
    name: str
    url: str


def _station(row: dict) -> RadioStation:
    if not isinstance(row, dict) or row.get("lastcheckok", 1) != 1:
        raise ValueError("Invalid station")
    url = row.get("url_resolved") or row.get("url")
    parse_stream_url(url)
    return RadioStation(station_uuid(row.get("stationuuid")), label(row.get("name")), url)


async def _request(path: str, params: dict) -> list:
    url = _API + path
    try:
        async with asyncio.timeout(12):
            target = await resolve_stream(url)
            connector = aiohttp.TCPConnector(resolver=PinnedResolver(target), use_dns_cache=False)
            async with aiohttp.ClientSession(
                connector=connector, cookie_jar=aiohttp.DummyCookieJar(), trust_env=False,
                auto_decompress=False, headers={"Accept": "application/json",
                    "Accept-Encoding": "identity", "User-Agent": "hass-ledvance/MusicStudio-1"},
            ) as session:
                async with session.get(url, params=params, allow_redirects=False) as response:
                    if (response.status != 200 or response.content_type != "application/json"
                            or response.headers.get("Content-Encoding", "identity").lower() != "identity"):
                        raise DirectoryUnavailable("Directory response rejected")
                    body = bytearray()
                    async for chunk in response.content.iter_chunked(16384):
                        if len(body) + len(chunk) > _MAX_BYTES:
                            raise DirectoryUnavailable("Directory response too large")
                        body.extend(chunk)
                    rows = json.loads(body.decode("utf-8"))
                    if not isinstance(rows, list) or len(rows) > 50:
                        raise DirectoryUnavailable("Invalid directory result")
                    return rows
    except (OSError, aiohttp.ClientError, ValueError, RecursionError):
        raise DirectoryUnavailable("Radio Browser unavailable") from None


async def search(*, name: str = "", tag: str = "", country: str = "",
                 language: str = "", limit: int = 25, offset: int = 0) -> tuple[RadioStation, ...]:
    """Filter one bounded page. Invalid provider rows cannot poison the page."""
    if type(limit) is not int or not 1 <= limit <= 50 or type(offset) is not int or not 0 <= offset <= 10000:
        raise ValueError("Invalid page")
    params = {"hidebroken": "true", "limit": str(limit), "offset": str(offset),
              "order": "clickcount", "reverse": "true"}
    for key, value in (("name", name), ("tag", tag), ("language", language), ("countrycode", country)):
        if value != "":
            params[key] = label(value)
    if country:
        if len(country) != 2 or not country.isascii() or not country.isalpha():
            raise ValueError("Invalid country code")
        params["countrycode"] = country.upper()
    results = {}
    for row in (await _request("search", params))[:limit]:
        try:
            station = _station(row)
        except ValueError:
            continue
        results.setdefault(station.uuid, station)
    return tuple(results.values())


async def lookup(uuid: str) -> RadioStation:
    """Only accept the requested UUID, even if the directory returns another row."""
    uuid = station_uuid(uuid)
    for row in await _request("byuuid/" + uuid, {}):
        try:
            station = _station(row)
        except ValueError:
            continue
        if station.uuid == uuid:
            return station
    raise DirectoryUnavailable("Station unavailable")
