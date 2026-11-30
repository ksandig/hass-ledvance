"""Native effect mapping tests without HA dependencies."""
from pathlib import Path
import sys
import types
import unittest

root = Path(__file__).resolve().parents[1] / "custom_components/hass_ledvance"
package = types.ModuleType("_scene_effects_test")
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
from _scene_effects_test.scene_effects import scene_effects, active_effect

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
        self.assertEqual(list(scene_effects(storage, "a", ["scene", "music"])), ["Read", "Own"])
        self.assertEqual(list(scene_effects(storage, "b", ["scene", "music"])), ["Own"])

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
        self.assertEqual(active_effect(A.upper(), result), "Own")
        self.assertEqual(active_effect(B, result), "Other")
        self.assertEqual(active_effect(None, result), "scene")

    def test_ambiguous_payload(self):
        storage = Storage([entry("user:1", "One", A), entry("user:2", "Two", A)])
        self.assertEqual(active_effect(A, scene_effects(storage, "a", ["scene"])), "scene")

    def test_unknown_values_not_exposed(self):
        storage = Storage([entry("user:1", "Unknown", "fffffeff" + "ffff" * 5)])
        self.assertEqual(scene_effects(storage, "a", ["scene"]), {})
        self.assertEqual(scene_effects(None, "a", ["scene"]), {})
