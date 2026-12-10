"""Transport counters and scenario schema regression."""
import pytest
from custom_components.hass_ledvance.music_testbridge import CountingAdapter


@pytest.mark.asyncio
async def test_counting_adapter_counts_only_attempted_frames():
    class Adapter:
        async def send_frame(self, frame, *, expires_at):
            return frame == "sent"

    adapter = CountingAdapter(Adapter())
    assert not await adapter.send_frame("expired", expires_at=0)
    assert await adapter.send_frame("sent", expires_at=1)
    assert adapter.attempted == 1
