import json
from custom_components.hass_ledvance.music_testbridge import read_grant

def test_local_grant(tmp_path):
    p = tmp_path / "grant.json"
    assert read_grant(p, "u", 100) is None
    grant = dict(user_id="u", entry_id="e", device_id="d", expires=200, allow_write=False)
    p.write_text(json.dumps(grant))
    assert read_grant(p, "u", 100) == grant
    assert read_grant(p, "other", 100) is None
    assert read_grant(p, "u", 200) is None
    grant["expires"] = 1001
    p.write_text(json.dumps(grant))
    assert read_grant(p, "u", 100) is None
