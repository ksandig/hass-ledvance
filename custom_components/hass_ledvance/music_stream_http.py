"""Isolated HTTP audio transport with pinned, validated DNS answers."""
from __future__ import annotations

import ipaddress
import socket
from collections.abc import AsyncIterator
from urllib.parse import urljoin, urlsplit

import aiohttp
from aiohttp.abc import AbstractResolver

from .music_stream_policy import StreamTarget, parse_stream_url, public_addresses, resolve_stream

_AUDIO_TYPES = frozenset({
    "audio/mpeg", "audio/mp3", "audio/aac", "audio/aacp",
    "audio/ogg", "application/ogg", "audio/flac", "audio/wav",
    "audio/x-wav", "audio/x-flac", "audio/mp4",
})
_REDIRECTS = frozenset({301, 302, 303, 307, 308})


class PinnedResolver(AbstractResolver):
    """Supply only approved numeric destinations for the original hostname."""

    def __init__(self, target: StreamTarget) -> None:
        if parse_stream_url(target.url) != (target.host, target.port):
            raise ValueError("Inconsistent stream target")
        self.target = target
        self.addresses = public_addresses(target.addresses)

    async def resolve(self, host: str, port: int = 0,
                      family: int = socket.AF_UNSPEC) -> list:
        if (host, port) != (self.target.host, self.target.port):
            raise OSError("Unapproved stream destination")
        records = []
        for address in self.addresses:
            kind = socket.AF_INET6 if ipaddress.ip_address(address).version == 6 else socket.AF_INET
            if family not in (socket.AF_UNSPEC, kind):
                continue
            records.append({
                "hostname": host, "host": address, "port": port,
                "family": kind, "proto": socket.IPPROTO_TCP,
                "flags": socket.AI_NUMERICHOST,
            })
        if not records:
            raise OSError("No approved address for requested family")
        return records

    async def close(self) -> None:
        pass


async def stream_bytes(url: str, *, max_redirects: int = 3) -> AsyncIterator[bytes]:
    """Read approved audio only; reauthorize each redirect with a fresh client.

    Keep the original URL hostname for Host, SNI and certificate verification.
    Never accept caller-supplied headers, proxies, cookies or TLS overrides.
    """
    if type(max_redirects) is not int or not 0 <= max_redirects <= 3:
        raise ValueError("Invalid redirect limit")
    for hop in range(max_redirects + 1):
        target = await resolve_stream(url)
        resolver = PinnedResolver(target)
        timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_connect=5, sock_read=10)
        connector = aiohttp.TCPConnector(
            resolver=resolver, use_dns_cache=False, family=socket.AF_UNSPEC,
            limit=1, force_close=True, ssl=True,
        )
        async with aiohttp.ClientSession(
            connector=connector, timeout=timeout, trust_env=False,
            cookie_jar=aiohttp.DummyCookieJar(), auto_decompress=False,
            headers={"Accept": "audio/*, application/ogg", "Accept-Encoding": "identity",
                     "Icy-MetaData": "0"},
        ) as session:
            async with session.get(url, allow_redirects=False) as response:
                if response.status in _REDIRECTS:
                    location = response.headers.get("Location")
                    if not location or hop == max_redirects:
                        raise ValueError("Stream redirect rejected")
                    if any(ord(c) <= 32 or ord(c) >= 127 or c == "\\" for c in location):
                        raise ValueError("Invalid stream redirect")
                    next_url = urljoin(url, location)
                    parse_stream_url(next_url)
                    if urlsplit(url).scheme == "https" and urlsplit(next_url).scheme != "https":
                        raise ValueError("Stream TLS downgrade rejected")
                    url = next_url
                    continue
                if response.status != 200:
                    raise OSError("Stream HTTP request unsuccessful")
                if response.content_type not in _AUDIO_TYPES:
                    raise ValueError("Unsupported stream media type")
                if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise ValueError("Encoded stream body unsupported")
                if response.headers.get("icy-metaint") is not None:
                    raise ValueError("Interleaved ICY metadata unsupported")
                async for chunk in response.content.iter_chunked(16384):
                    if chunk:
                        yield chunk
                return
