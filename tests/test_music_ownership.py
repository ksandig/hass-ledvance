"""Exclusive device reservations and generation fencing."""
import pytest

from custom_components.hass_ledvance.music_ownership import DeviceOwnership


def test_cross_entry_and_session_exclusivity():
    owner = DeviceOwnership()
    lease = owner.acquire("device", "entry-a", "session-a")
    assert owner.acquire("device", "entry-a", "session-a") == lease
    with pytest.raises(RuntimeError):
        owner.acquire("device", "entry-b", "session-a")
    with pytest.raises(RuntimeError):
        owner.acquire("device", "entry-a", "session-b")
    assert owner.permits_output(lease)
    assert owner.count == 1


def test_retirement_blocks_output_and_reacquisition_until_release():
    owner = DeviceOwnership()
    lease = owner.acquire("device", "entry", "session")
    assert not owner.release(lease)
    assert owner.begin_retire(lease)
    assert not owner.permits_output(lease)
    with pytest.raises(RuntimeError):
        owner.acquire("device", "entry", "session")
    assert owner.release(lease)
    new = owner.acquire("device", "entry", "session")
    assert new != lease
    assert not owner.begin_retire(lease)
    assert not owner.release(lease)
    assert owner.permits_output(new)


def test_seal_keeps_recovery_claims_and_blocks_output():
    owner = DeviceOwnership()
    a = owner.acquire("a", "entry-a", "session")
    b = owner.acquire("b", "entry-b", "session")
    owner.seal()
    assert not owner.permits_output(a)
    assert not owner.permits_output(b)
    assert owner.leases_for_entry("entry-a") == (a,)
    assert owner.count == 2
    with pytest.raises(RuntimeError):
        owner.acquire("c", "entry-a", "session")
    assert owner.release(a)
    assert owner.count == 1


@pytest.mark.parametrize("ids", [("", "entry", "session"), ("device", " ", "session"), ("device", "entry", "")])
def test_invalid_identity(ids):
    with pytest.raises(ValueError):
        DeviceOwnership().acquire(*ids)
