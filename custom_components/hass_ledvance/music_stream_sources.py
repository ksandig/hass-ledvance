"""Internal, owner-scoped station authorization and lazy decoder readiness.

No public registration endpoint. Trusted callers must authenticate the owner
and authorize station selection before issuing a capability.
"""
from __future__ import annotations

import asyncio
import importlib
import shutil
from uuid import uuid4

from .music_sessions import SourceKey
from .music_stream_policy import parse_stream_url


def check_decoder_dependencies() -> None:
    """Check optional hybrid dependencies outside the HA event loop."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("FFmpeg executable unavailable")
    try:
        importlib.import_module("numpy")
    except ImportError as exc:
        raise RuntimeError("NumPy unavailable") from exc


class AuthorizedStreams:
    """Bounded immutable capabilities; revocation forbids subsequent admission."""

    def __init__(self, *, capacity: int = 64) -> None:
        if type(capacity) is not int or not 1 <= capacity <= 1024:
            raise ValueError("Invalid stream capability capacity")
        self._capacity = capacity
        self._urls: dict[SourceKey, str] = {}

    def issue(self, owner: str, url: str) -> SourceKey:
        if not isinstance(owner, str) or not owner or len(owner) > 256:
            raise ValueError("Invalid stream owner")
        parse_stream_url(url)
        if len(self._urls) >= self._capacity:
            raise RuntimeError("Stream capability capacity exceeded")
        source = SourceKey(owner, uuid4().hex, "hybrid")
        self._urls[source] = url
        return source

    def resolve(self, source: SourceKey) -> str:
        try:
            return self._urls[source]
        except KeyError:
            raise PermissionError("Unknown or unauthorized stream source") from None

    def revoke(self, source: SourceKey) -> None:
        self._urls.pop(source, None)

    def clear(self) -> None:
        self._urls.clear()
