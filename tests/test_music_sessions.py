"""Regression tests for the E3c.1 session registry."""
from dataclasses import replace
from time import monotonic

import pytest

from custom_components.hass_ledvance.music_sessions import (
    AudioFeature,
    MusicSessions,
    SourceKey,
)


def frame(sequence=1, **changes):
    return replace(
        AudioFeature(sequence, sequence * 0.05, 0.1, 0.2, 0.03, (0.1,) * 6, monotonic()),
        **changes,
    )


def test_shared_source():
    manager = MusicSessions()
    source = SourceKey("owner", "station", "hybrid")
    producer = manager.attach("light1", source)
    assert manager.attach("light2", source) == producer
    assert manager.counts == (1, 2)
    feature = frame()
    assert manager.publish(producer, feature)
    assert manager.latest("light1") is feature
    assert manager.latest("light2") is feature
    manager.detach("light1")
    assert manager.counts == (1, 1)
    manager.detach("light2")
    assert manager.counts == (0, 0)
    assert not manager.publish(producer, frame(2))


def test_generation_fencing():
    manager = MusicSessions()
    source = SourceKey("owner", "station", "direct")
    old = manager.attach("light", source)
    assert manager.publish(old, frame())
    new = manager.renew(old)
    assert manager.latest("light") is None
    assert not manager.publish(old, frame(2))
    assert manager.publish(new, frame())
    manager.detach("light")
    replacement = manager.attach("light", source)
    assert replacement != new
    assert not manager.publish(new, frame(2))


def test_source_transfer():
    manager = MusicSessions()
    old = manager.attach("light1", SourceKey("owner", "a", "direct"))
    manager.attach("light2", old.source)
    assert manager.publish(old, frame())
    new = manager.attach("light1", SourceKey("owner", "b", "hybrid"))
    assert manager.latest("light1") is None
    assert manager.latest("light2") is not None
    assert manager.counts == (2, 2)
    assert manager.publish(new, frame())
    assert manager.publish(old, frame(2))


def test_owner_isolation():
    manager = MusicSessions()
    one = manager.attach("one", SourceKey("owner1", "station", "hybrid"))
    two = manager.attach("two", SourceKey("owner2", "station", "hybrid"))
    assert one != two
    assert manager.counts == (2, 2)
    with pytest.raises(PermissionError):
        manager.attach("one", two.source)
    assert manager.publish(one, frame())
    assert manager.latest("two") is None


@pytest.mark.parametrize("changes", [
    {"rms": float("nan")},
    {"peak": float("inf")},
    {"flux": -0.1},
    {"bands": (0.1,) * 5},
    {"received": float("inf")},
    {"received": monotonic() + 100000},
    {"sequence": True},
])
def test_invalid_features(changes):
    manager = MusicSessions()
    producer = manager.attach("light", SourceKey("owner", "station", "direct"))
    assert not manager.publish(producer, frame(**changes))
    assert manager.latest("light") is None


def test_order_and_freshness():
    manager = MusicSessions()
    producer = manager.attach("light", SourceKey("owner", "station", "direct"))
    assert manager.publish(producer, frame(received=monotonic() - 2))
    assert manager.latest("light") is None
    assert not manager.publish(producer, frame())
    assert not manager.publish(producer, frame(2, audio_time=0))
    assert manager.publish(producer, frame(2))
    assert manager.latest("light") is not None


def test_close():
    manager = MusicSessions()
    producer = manager.attach("light", SourceKey("owner", "station", "direct"))
    manager.close()
    manager.close()
    assert manager.counts == (0, 0)
    assert manager.latest("light") is None
    assert not manager.publish(producer, frame())
    with pytest.raises(RuntimeError):
        manager.attach("light", producer.source)
