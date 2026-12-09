"""Bounded subprocess transport for trusted decoder commands.

Callers must supply an internally built argv, never user-provided commands.
Stream URL policy, PCM analysis and retry scheduling belong to later layers.
"""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from math import isfinite


async def _finish(process: asyncio.subprocess.Process, grace: float) -> None:
    # Drain stdout while waiting; Process.wait alone may deadlock on a full pipe.
    assert process.stdout is not None

    async def drain() -> None:
        while await process.stdout.read(65536):
            pass

    reader = asyncio.create_task(drain())
    try:
        if process.returncode is None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
        try:
            await asyncio.wait_for(process.wait(), grace)
        except TimeoutError:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await asyncio.wait_for(process.wait(), grace)
        await asyncio.wait_for(reader, grace)
    finally:
        if not reader.done():
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)


async def _complete(task: asyncio.Task):
    """Wait for owned work despite repeated cancellation; then propagate it."""
    cancelled = False
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            cancelled = True
    result = task.result()
    if cancelled:
        raise asyncio.CancelledError
    return result


@asynccontextmanager
async def decoder_process(
    argv: Sequence[str], *, grace: float = 3.0, pipe_input: bool = False
) -> AsyncIterator[asyncio.subprocess.Process]:
    """Own a single direct subprocess, including cancellation during spawn."""
    if not argv or isinstance(argv, (str, bytes)):
        raise ValueError("Expected trusted decoder argv")
    if not isfinite(grace) or grace <= 0:
        raise ValueError("Invalid shutdown grace")
    spawn = asyncio.create_task(
        asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.PIPE if pipe_input else asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    )
    process = None
    try:
        process = await _complete(spawn)
        yield process
    finally:
        # A cancelled startup may still have created a process.
        if process is None and spawn.done() and not spawn.cancelled():
            if spawn.exception() is None:
                process = spawn.result()
        if process is not None:
            await _complete(asyncio.create_task(_finish(process, grace)))


async def read_pcm(
    process: asyncio.subprocess.Process, size: int, *, timeout: float = 10.0
) -> bytes:
    """Read an exact PCM block; timeout and EOF propagate to the owner."""
    if size <= 0 or not isfinite(timeout) or timeout <= 0:
        raise ValueError("Invalid PCM read parameters")
    assert process.stdout is not None
    return await asyncio.wait_for(process.stdout.readexactly(size), timeout)
