"""Bounded retry worker for trusted local PCM sources.

Network resolution and public authorization are intentionally not implemented.
"""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from dataclasses import replace
from pathlib import Path
from time import monotonic

from .music_fft import PCMAnalyzer
from .music_ffmpeg import pcm_blocks
from .music_sessions import AudioFeature, Producer, SourceKey


class LocalAnalysisWorker:
    """One sequential decoder per worker, with paced features and bounded retries."""

    def __init__(
        self,
        resolve: Callable[[SourceKey], Path],
        *,
        delays: tuple[float, ...] = (2, 4, 8, 15, 15),
        blocks: Callable[[Path], AsyncIterator[bytes]] = pcm_blocks,
    ) -> None:
        if len(delays) > 5 or any(not 0 <= delay <= 15 for delay in delays):
            raise ValueError("Invalid retry policy")
        self._resolve = resolve
        self._delays = delays
        self._blocks = blocks

    async def __call__(
        self, producer: Producer, publish: Callable[[Producer, AudioFeature], bool]
    ) -> None:
        source = self._resolve(producer.source)
        sequence = 0
        audio_end = 0.0
        for attempt in range(len(self._delays) + 1):
            analyzer = PCMAnalyzer()
            started = monotonic()
            offset = audio_end
            try:
                async with aclosing(self._blocks(source)) as chunks:
                    async for chunk in chunks:
                        for frame in analyzer.feed(chunk):
                            await asyncio.sleep(max(0.0, started + frame.audio_time - monotonic()))
                            sequence += 1
                            audio_end = offset + frame.audio_time
                            if not publish(producer, replace(
                                frame, sequence=sequence, audio_time=audio_end,
                                received=monotonic(),
                            )):
                                return
                # A finite local file ends normally; do not loop it.
                return
            except (OSError, TimeoutError, RuntimeError) as exc:
                if isinstance(exc, FileNotFoundError):
                    raise
                if attempt == len(self._delays):
                    raise
                # Reserve a discontinuity in the audio clock to reset temporal history.
                audio_end += 1.0
                await asyncio.sleep(self._delays[attempt])
