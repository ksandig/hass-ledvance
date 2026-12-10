"""Package B virtual system qualification with controlled devices and audio."""
import asyncio
from unittest.mock import patch
import io
import shutil
import struct
import wave

import pytest

from custom_components.hass_ledvance.music_lifecycle import MusicLifecycle
from custom_components.hass_ledvance.music_runtime import MusicRuntime
from custom_components.hass_ledvance.music_quota import MusicQuota
from custom_components.hass_ledvance.music_effect_engine import Settings
from custom_components.hass_ledvance.music_sessions import SourceKey
from custom_components.hass_ledvance.music_recovery_controller import ExternalDeviceChange
from custom_components.hass_ledvance.music_stream_decoder import stream_pcm_blocks


class VirtualLight:
    def __init__(self):
        self.original = {"20": False, "21": "white", "22": 298, "23": 154,
                         "24": "008002F8008D", "25": "00010203"}
        self.state = self.original.copy()
        self.frames = []
        self.writes = []
        self.sent = asyncio.Event()
        self.check = asyncio.Event()

    async def read_dps(self):
        return self.state.copy()

    async def write_dps(self, values):
        self.writes.append(values.copy())
        self.state.update(values)

    async def send_frame(self, frame, *, expires_at):
        self.frames.append(frame)
        self.sent.set()
        return True

    async def check_active(self):
        self.check.set()
        if not self.state["20"] or self.state["21"] != "music":
            raise ExternalDeviceChange("External mode")


@pytest.mark.asyncio
async def test_cancelled_new_subscription_releases_quota():
    entered, release = asyncio.Event(), asyncio.Event()

    async def admit(source):
        entered.set()
        await release.wait()

    async def worker(*args):
        await asyncio.Future()

    quota = MusicQuota()
    runtime = MusicRuntime(worker, quota=quota, admit=admit)
    task = asyncio.create_task(runtime.attach("light", SourceKey("owner", "station", "hybrid")))
    try:
        await asyncio.wait_for(entered.wait(), 2)
        task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 2)
        assert runtime.counts == (0, 0, 0)
        assert quota.counts == (0, 0, 0)
    finally:
        release.set()
        await asyncio.gather(task, return_exceptions=True)
        await runtime.close()


@pytest.mark.asyncio
async def test_external_change_during_audio_hold(hass, tmp_path, monkeypatch):
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    lifecycle = MusicLifecycle(hass)
    device = VirtualLight()
    try:
        lifecycle.add("entry")
        await lifecycle.async_load_recovery()
        lease, _ = await lifecycle.async_start_device(
            "entry", "light", "session", device, SourceKey("owner", "direct", "direct"), Settings()
        )
        await asyncio.wait_for(device.check.wait(), 2)
        device.state.update({"21": "colour", "20": True})
        expected = device.state.copy()

        async def stopped():
            while lease in lifecycle._adapters:
                await asyncio.sleep(.01)

        await asyncio.wait_for(stopped(), 2)
        assert device.state == expected
        assert device.frames == []
        assert device.writes == [{"21": "music", "20": True}]
        assert lifecycle.recovery.pending()[0].disposition == "superseded"
        assert lifecycle.quota.counts == (0, 0, 0)
    finally:
        await lifecycle.close()


@pytest.mark.asyncio
async def test_explicit_stop_does_not_restore_over_external_mode(hass, tmp_path, monkeypatch):
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    lifecycle = MusicLifecycle(hass)
    device = VirtualLight()
    try:
        lifecycle.add("entry")
        await lifecycle.async_load_recovery()
        lease, _ = await lifecycle.async_start_device(
            "entry", "light", "session", device, SourceKey("owner", "direct", "direct"), Settings()
        )
        device.state.update({"21": "scene", "20": True})
        expected = device.state.copy()
        await lifecycle.async_stop_device(lease)
        assert device.state == expected
        assert lifecycle.recovery.pending()[0].disposition == "superseded"
        assert device.writes == [{"21": "music", "20": True}]
    finally:
        await lifecycle.close()


@pytest.mark.asyncio
async def test_virtual_hybrid_pipeline_and_revocation(hass, tmp_path, monkeypatch):
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg executable unavailable")
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    lifecycle = MusicLifecycle(hass)
    source = lifecycle.streams.issue("owner", "https://radio.example.org/live")
    a, b = VirtualLight(), VirtualLight()
    closed = asyncio.Event()
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(22050)
        file.writeframes(struct.pack("<44100h", *([1000, -1000] * 22050)))
    data = buffer.getvalue()

    async def audio_bytes(url):
        assert url == "https://radio.example.org/live"
        try:
            for pos in range(0, len(data), 4096):
                yield data[pos:pos+4096]
            await asyncio.Future()
        finally:
            closed.set()

    try:
        runtime = lifecycle.add("entry")
        await lifecycle.async_load_recovery()
        lifecycle._worker._blocks = lambda url: stream_pcm_blocks(audio_bytes(url))
        with patch("custom_components.hass_ledvance.music_lifecycle.check_decoder_dependencies"):
            first, p1 = await lifecycle.async_start_device("entry", "a", "s1", a, source, Settings())
            second, p2 = await lifecycle.async_start_device("entry", "b", "s2", b, source, Settings(output="white"))
        assert p1 == p2
        await asyncio.wait_for(asyncio.gather(a.sent.wait(), b.sent.wait()), 5)
        assert lifecycle.quota.counts == (1, 2, 1)
        await lifecycle.async_revoke_source(source)
        assert closed.is_set()
        assert a.state == a.original and b.state == b.original
        assert lifecycle.recovery.pending() == ()
        assert lifecycle.ownership.count == 0
        assert lifecycle.quota.counts == (0, 0, 0)
        assert runtime.counts == (0, 0, 0)
        assert not lifecycle.recovery.permits_output(first)
        assert not lifecycle.recovery.permits_output(second)
        with pytest.raises(PermissionError):
            await runtime.attach("a", source)
    finally:
        await lifecycle.close()


@pytest.mark.asyncio
async def test_domain_capacity_32_lights_and_eight_sources():
    async def worker(*args):
        raise AssertionError("Unexpected decoder")
    quota = MusicQuota()
    runtimes = [MusicRuntime(worker, quota=quota) for _ in range(8)]
    try:
        for i, runtime in enumerate(runtimes):
            source = SourceKey("owner", str(i), "direct")
            for j in range(4):
                await runtime.attach(str(j), source)
        assert quota.counts == (8, 32, 0)
        with pytest.raises(RuntimeError, match="Domain"):
            await runtimes[0].attach("extra", SourceKey("owner", "0", "direct"))
        await runtimes[0].close()
        await runtimes[1].attach("extra", SourceKey("owner", "new", "direct"))
        assert quota.counts == (8, 29, 0)
    finally:
        await asyncio.gather(*(runtime.close() for runtime in runtimes))
    assert quota.counts == (0, 0, 0)
