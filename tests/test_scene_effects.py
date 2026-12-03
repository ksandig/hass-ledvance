"""Native effect mapping tests without HA dependencies."""
from pathlib import Path
import sys
import types
import unittest

root = Path(__file__).resolve().parents[1] / "custom_components/hass_ledvance"
package = types.ModuleType("_scene_effects_test")
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
from _scene_effects_test.scene_effects import scene_effects, scene_effect_aliases, legacy_scene_effects, active_effect, SceneIdentity

A = "010d0d0000000000000003e801f4"
B = "010d0d0000000000000003e803e8"


def entry(id, name, payload):
    return types.SimpleNamespace(id=id, name=name, payload=payload)


class Storage:
    def __init__(self, users=(), presets=()):
        self._users = users
        self._presets = presets

    def users(self):
        return self._users

    def catalog(self, device_id):
        return self._presets if device_id == "a" else ()


class SceneEffectTests(unittest.TestCase):
    def test_device_catalog_and_user_scenes(self):
        storage = Storage([entry("user:1", "Own", A)], [entry("tuya:1", "Read", B)])
        self.assertEqual(list(scene_effects(storage, "a", ["scene", "music"])), ["Tuya - Read", "custom - Own"])
        self.assertEqual(list(scene_effects(storage, "b", ["scene", "music"])), ["custom - Own"])

    def test_collision_and_reserved_names(self):
        storage = Storage([entry("user:1", "scene", A), entry("user:2", "Read", A),
                           entry("user:3", "Read [user:2]", A)],
                          [entry("tuya:1", "Read", B)])
        result = scene_effects(storage, "a", ["scene", "music"])
        self.assertEqual(len(result), 4)
        self.assertNotIn("scene", result)
        self.assertEqual({e.id for e in result.values()}, {"user:1", "user:2", "user:3", "tuya:1"})

    def test_full_payload_match(self):
        storage = Storage([entry("user:1", "Own", A), entry("user:2", "Other", B)])
        result = scene_effects(storage, "a", ["scene"])
        self.assertEqual(active_effect(A.upper(), result), "custom - Own")
        self.assertEqual(active_effect(B, result), "custom - Other")
        self.assertEqual(active_effect(None, result), "scene")

    def test_ambiguous_payload(self):
        storage = Storage([entry("user:1", "One", A), entry("user:2", "Two", A)])
        self.assertEqual(active_effect(A, scene_effects(storage, "a", ["scene"])), "scene")

    def test_unknown_values_not_exposed(self):
        storage = Storage([entry("user:1", "Unknown", "fffffeff" + "ffff" * 5)])
        self.assertEqual(scene_effects(storage, "a", ["scene"]), {})
        self.assertEqual(scene_effects(None, "a", ["scene"]), {})

    def test_preferred_id_and_rename(self):
        storage = Storage([entry("user:1", "One", A), entry("user:2", "Two", A)])
        effects = scene_effects(storage, "a", ["scene"])
        identity = SceneIdentity()
        identity.accepted("a", "user:2", A, lan=True)
        self.assertEqual(active_effect(A, effects, identity.preferred("a", effects, A)), "custom - Two")
        self.assertIsNone(identity.preferred("b", effects, A))
        renamed = {"Renamed": effects["custom - Two"], "One": effects["custom - One"]}
        self.assertEqual(active_effect(A, renamed, identity.preferred("a", renamed, A)), "Renamed")
        self.assertIsNone(identity.preferred("a", {"One": effects["custom - One"]}, A))

    def test_cloud_pending_and_external_change(self):
        identity = SceneIdentity()
        effects = scene_effects(Storage([entry("1", "One", A), entry("2", "Two", A)]), "a", [])
        dev = types.SimpleNamespace(is_online=True, dps_map={"switch_led":"20","work_mode":"21","scene_data":"25"}, dps={"20":True,"21":"scene","25":A})
        identity.accepted("a", "2", A, lan=False)
        self.assertIsNone(identity.preferred("a", effects, A))
        identity.observe("a", dev)
        self.assertEqual(identity.preferred("a", effects, A), "2")
        dev.dps["25"] = B
        identity.observe("a", dev)
        dev.dps["25"] = A
        self.assertIsNone(identity.preferred("a", effects, A))


    def test_legacy_and_bilingual_command_aliases(self):
        storage = Storage([entry("user:1", "Own", A)], [entry("tuya:1", "Read", B)])
        aliases = scene_effect_aliases(storage, "a", ["scene"])
        for name in ("Own", "custom - Own", "Eigene - Own"):
            self.assertEqual(aliases[name].id, "user:1")
        for name in ("Read", "Tuya - Read"):
            self.assertEqual(aliases[name].id, "tuya:1")
        self.assertEqual(list(scene_effects(storage, "a", ["scene"], language="de-DE")),
                         ["Tuya - Read", "Eigene - Own"])

    def test_legacy_name_cannot_be_shadowed(self):
        storage = Storage([entry("user:1", "Tuya - Read", A)], [entry("tuya:1", "Read", B)])
        aliases = scene_effect_aliases(storage, "a", [])
        self.assertEqual(aliases["Tuya - Read"].id, "user:1")
        names = scene_effects(storage, "a", [])
        self.assertNotIn("Tuya - Read", names)
        self.assertEqual({p.id for p in names.values()}, {"user:1", "tuya:1"})
        self.assertEqual(len(names), 2)

    def test_same_header_different_payload_not_matched(self):
        storage = Storage([entry("user:1", "Own", A)])
        self.assertEqual(active_effect(B, scene_effects(storage, "a", [])), "scene")
