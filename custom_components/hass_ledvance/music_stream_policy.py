"""Strict URL admission for the future HTTP audio transport.

Validation alone is not network authorization. A transport must pin an
approved address, preserve TLS hostname verification, and prohibit redirects
or revalidate each redirect before connecting. Never pass these URLs to FFmpeg.
"""
from __future__ import annotations

import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True, slots=True)
class StreamTarget:
    url: str
    host: str
    port: int
    addresses: tuple[str, ...]


def parse_stream_url(url: str) -> tuple[str, int]:
    """Accept only uncredentialed HTTP(S) URLs on conventional ports."""
    if not isinstance(url, str) or not url or len(url) > 2048:
        raise ValueError("Invalid stream URL")
    if any(ord(c) <= 32 or ord(c) >= 127 or c == "\\" for c in url):
        raise ValueError("Invalid stream URL characters")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("Unsupported stream protocol")
    if parts.username is not None or parts.password is not None or parts.fragment or "%" in parts.netloc:
        raise ValueError("Unsupported stream authority")
    port = parts.port if parts.port is not None else (443 if parts.scheme == "https" else 80)
    if port != (443 if parts.scheme == "https" else 80):
        raise ValueError("Unsupported stream port")
    host = parts.hostname
    if host.endswith(".") or "." not in host or host.endswith((".localhost", ".local", ".internal", ".home.arpa")):
        raise ValueError("Unsupported stream hostname")
    # Require DNS names; numeric literals and legacy numeric encodings are rejected.
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("Literal stream addresses unsupported")
    labels = host.split(".")
    if (not labels[-1].isalpha() and not labels[-1].startswith("xn--")
            or any(not label or len(label) > 63 or label[0] == "-" or label[-1] == "-"
                   or not all(c.isascii() and (c.isalnum() or c == "-") for c in label)
                   for label in labels)):
        raise ValueError("Invalid stream hostname")
    return host, port


def public_addresses(addresses) -> tuple[str, ...]:
    """Reject the entire DNS result if any address is non-public."""
    result = set()
    for value in addresses:
        address = ipaddress.ip_address(value)
        if isinstance(address, ipaddress.IPv6Address) and (
            address.ipv4_mapped is not None or address.sixtofour is not None
            or address.teredo is not None or address.scope_id is not None
            or address in ipaddress.ip_network("64:ff9b::/96")
            or address in ipaddress.ip_network("64:ff9b:1::/48")
        ):
            raise ValueError("Unsupported translated stream address")
        if not address.is_global or address.is_multicast or address.is_reserved:
            raise ValueError("Non-public stream destination")
        result.add(str(address))
    if not result or len(result) > 16:
        raise ValueError("Invalid stream DNS result")
    return tuple(sorted(result))


async def resolve_stream(url: str) -> StreamTarget:
    host, port = parse_stream_url(url)
    records = await asyncio.wait_for(
        asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM), 5.0
    )
    return StreamTarget(url, host, port, public_addresses(row[4][0] for row in records))
