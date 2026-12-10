"""Internal live radio analysis worker with bounded reconnect and paced features."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from dataclasses import replace
from math import isfinite
from time import monotonic

from .music_fft import PCMAnalyzer
from .music_sessions import AudioFeature, Producer, SourceKey
from .music_stream_decoder import stream_pcm_blocks
from .music_stream_http import stream_bytes
from .music_stream_policy import parse_stream_url


def live_pcm(url: str) -> AsyncIterator[bytes]:
    return stream_pcm_blocks(stream_bytes(url))


class LiveAnalysisWorker:
    """Resolve an authorized source once; reconnect sequentially, never overlap."""

    def __init__(
        self, resolve: Callable[[SourceKey], str], *,
        blocks: Callable[[str], AsyncIterator[bytes]] = live_pcm,
        delays: tuple[float, ...] = (2, 4, 8, 15, 15),
        stable_seconds: float = 30.0,
        clock: Callable[[], float] = monotonic,
        sleep=asyncio.sleep,
    ) -> None:
        if len(delays) > 5 or any(not isfinite(d) or not 0 <= d <= 15 for d in delays):
            raise ValueError("Invalid live retry policy")
        if not isfinite(stable_seconds) or stable_seconds <= 0:
            raise ValueError("Invalid stable interval")
        self._resolve = resolve
        self._blocks = blocks
        self._delays = delays
        self._stable = stable_seconds
        self._clock = clock
        self._sleep = sleep

    async def __call__(self, producer: Producer, publish) -> None:
        if producer.source.mode != "hybrid":
            raise ValueError("Live worker requires hybrid source")
        url = self._resolve(producer.source)
        parse_stream_url(url)
        sequence = 0
        audio_end = 0.0
        failures = 0
        while True:
            # Revocation must also prevent the next reconnect.
            if self._resolve(producer.source) != url:
                raise PermissionError("Stream authorization changed")
            analyzer = PCMAnalyzer()
            origin = None
            first_delivery = None
            offset = audio_end
            last_delivery = None
            try:
                async with aclosing(self._blocks(url)) as chunks:
                    async for chunk in chunks:
                        if not isinstance(chunk, bytes) or len(chunk) > 44100:
                            raise ValueError("Invalid live PCM block")
                        for frame in analyzer.feed(chunk):
                            now = self._clock()
                            if origin is None:
                                origin = now - frame.audio_time
                            deadline = origin + frame.audio_time
                            # Do not replay a backlog in a burst. Drop late
                            # windows, retaining their true audio-clock offset.
                            audio_end = offset + frame.audio_time
                            if now - deadline > 1.0:
                                raise OSError("Live audio backlog exceeded")
                            if now - deadline > .25:
                                continue
                            if last_delivery is not None:
                                deadline = max(deadline, last_delivery + .049)
                            await self._sleep(max(0.0, deadline - self._clock()))
                            now = self._clock()
                            if now - (origin + frame.audio_time) > .25:
                                continue
                            sequence += 1
                            if not publish(producer, replace(
                                frame, sequence=sequence, audio_time=audio_end,
                                received=now,
                            )):
                                return
                            if first_delivery is None:
                                first_delivery = now
                            elif last_delivery is not None and now - last_delivery > .5:
                                first_delivery = now
                            last_delivery = now
                            if now - first_delivery >= self._stable:
                                failures = 0
                raise OSError("Live stream ended")
            except (OSError, TimeoutError, RuntimeError) as exc:
                if isinstance(exc, FileNotFoundError) or failures >= len(self._delays):
                    raise
                delay = self._delays[failures]
                failures += 1
                audio_end += 1.0
                await self._sleep(delay)
