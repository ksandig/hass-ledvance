"""Internal authorization and lifecycle wiring without public network access."""
import asyncio
import struct
from unittest.mock import patch

import pytest

from custom_components.hass_ledvance.music_lifecycle import MusicLifecycle
from custom_components.hass_ledvance.music_sessions import SourceKey
from custom_components.hass_ledvance.music_stream_sources import AuthorizedStreams, check_decoder_dependencies

URL = "https://radio.example.org/live"


def test_capability_is_opaque_owner_scoped_and_bounded():
    streams = AuthorizedStreams(capacity=1)
    source = streams.issue("owner", URL)
    assert source.identity != URL
    assert streams.resolve(source) == URL
    with pytest.raises(PermissionError):
        streams.resolve(SourceKey("other", source.identity, "hybrid"))
    with pytest.raises(RuntimeError, match="capacity"):
        streams.issue("owner", URL)
    streams.revoke(source)
    with pytest.raises(PermissionError):
        streams.resolve(source)
    assert streams.issue("owner", URL) != source


@pytest.mark.parametrize("dependency", ["ffmpeg", "numpy"])
def test_missing_dependency_is_explicit(dependency):
    with patch("shutil.which", return_value=None if dependency == "ffmpeg" else "/usr/bin/ffmpeg"), patch(
        "importlib.import_module", side_effect=ImportError
    ):
        with pytest.raises(RuntimeError, match="FFmpeg|NumPy"):
            check_decoder_dependencies()


@pytest.mark.asyncio
async def test_default_lifecycle_authorizes_before_subscription(hass):
    lifecycle = MusicLifecycle(hass)
    runtime = lifecycle.add("entry")
    try:
        with pytest.raises(PermissionError):
            await runtime.attach("device", SourceKey("owner", URL, "hybrid"))
        assert runtime.counts == (0, 0, 0)
        source = lifecycle.streams.issue("owner", URL)
        with patch("custom_components.hass_ledvance.music_lifecycle.check_decoder_dependencies",
                   side_effect=RuntimeError("FFmpeg executable unavailable")):
            with pytest.raises(RuntimeError, match="FFmpeg"):
                await runtime.attach("device", source)
        assert runtime.counts == (0, 0, 0)
        assert lifecycle.quota.counts == (0, 0, 0)
        await runtime.attach("device", SourceKey("owner", "direct", "direct"))
        assert runtime.counts == (1, 1, 0)
    finally:
        await lifecycle.close()


@pytest.mark.asyncio
async def test_default_worker_is_wired_and_unload_closes_source(hass):
    lifecycle = MusicLifecycle(hass)
    runtime = lifecycle.add("entry")
    source = lifecycle.streams.issue("owner", URL)
    ready, closed = asyncio.Event(), asyncio.Event()

    async def blocks(url):
        assert url == URL
        try:
            yield struct.pack("<4096h", *([1000] * 4096))
            ready.set()
            await asyncio.Future()
        finally:
            closed.set()

    try:
        lifecycle._worker._blocks = blocks
        with patch("custom_components.hass_ledvance.music_lifecycle.check_decoder_dependencies"):
            await runtime.attach("device", source)
        await asyncio.wait_for(ready.wait(), 2)
        assert runtime.latest("device") is not None
        await lifecycle.remove("entry")
        assert closed.is_set()
        assert lifecycle.quota.counts == (0, 0, 0)
    finally:
        await lifecycle.close()
    with pytest.raises(PermissionError):
        lifecycle.streams.resolve(source)
