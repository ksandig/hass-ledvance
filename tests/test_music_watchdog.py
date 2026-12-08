"""Watchdog policy tests with synthetic monotonic time."""
import pytest

from custom_components.hass_ledvance.music_watchdog import Health, SessionWatchdog


def test_startup_timeout_is_latched():
    watch = SessionWatchdog(100)
    assert watch.check(119.99) == Health.HOLD
    assert watch.check(120) == Health.STOP
    assert watch.reason == "startup_timeout"
    watch.observe(121, 121)
    assert watch.check(121) == Health.STOP


def test_short_and_long_gap_then_recovery():
    watch = SessionWatchdog(100)
    watch.observe(101, 101)
    assert watch.check(101.5) == Health.LIVE
    assert watch.check(103) == Health.HOLD
    assert watch.check(111) == Health.HOLD
    watch.observe(111, 111)
    assert watch.check(111) == Health.LIVE
    assert watch.check(200.99) == Health.HOLD
    assert watch.check(201) == Health.STOP
    assert watch.reason == "audio_timeout"


def test_invalid_or_stale_features_do_not_extend_lifetime():
    watch = SessionWatchdog(100)
    watch.observe(101, 101)
    for received in (99, 102, float("nan"), 300):
        watch.observe(received, 105)
    assert watch.last_feature == 101
    assert watch.check(191) == Health.STOP


@pytest.mark.parametrize("reason", ["lan_failure", "journal_failure", "owner_revoked"])
def test_terminal_fault_is_immediate_and_preserved(reason):
    watch = SessionWatchdog(100)
    watch.observe(101, 101)
    watch.fault(reason)
    watch.fault("another")
    assert watch.check(101) == Health.STOP
    assert watch.reason == reason
