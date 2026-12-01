"""Verify scene commands without network or Home Assistant."""
import json
from pathlib import Path
import sys
import types
import unittest

root = Path(__file__).resolve().parents[1] / "custom_components/hass_ledvance"
package = types.ModuleType("_scene_commands_test")
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
from _scene_commands_test.scene_commands import build_scene_command, supports_scene

PAYLOAD = "04323202000003e8015e0000000032320200f003e8015e00000000"


class SceneCommandTests(unittest.TestCase):
    def setUp(self):
        self.dev = types.SimpleNamespace(
            device_type="light",
            dps_map={"switch_led": "20", "work_mode": "21", "scene_data": "25"},
            schema=[
                {"id": 20, "code": "switch_led", "mode": "rw"},
                {"id": 21, "code": "work_mode", "mode": "rw",
                 "property": {"range": ["white", "colour", "scene"]}},
                {"id": 25, "code": "scene_data", "mode": "rw"},
            ],
        )

    def test_neonflex_command(self):
        self.assertEqual(build_scene_command(self.dev, PAYLOAD.upper()),
                         {"20": True, "21": "scene", "25": PAYLOAD})

    def test_json_schema_property(self):
        self.dev.schema[1]["property"] = json.dumps(self.dev.schema[1]["property"])
        self.assertEqual(build_scene_command(self.dev, PAYLOAD)["21"], "scene")

    def test_schema_driven_ids(self):
        self.dev.dps_map = {"switch_led": "1", "work_mode": "2", "scene_data": "6"}
        for row, dp in zip(self.dev.schema, (1, 2, 6)):
            row["id"] = dp
        self.assertEqual(build_scene_command(self.dev, PAYLOAD),
                         {"1": True, "2": "scene", "6": PAYLOAD})

    def test_unverified_v2(self):
        self.dev.dps_map["scene_data_v2"] = self.dev.dps_map.pop("scene_data")
        with self.assertRaises(ValueError):
            build_scene_command(self.dev, PAYLOAD)

    def test_read_only(self):
        self.dev.schema[2]["mode"] = "ro"
        with self.assertRaises(ValueError):
            build_scene_command(self.dev, PAYLOAD)

    def test_missing_scene_mode(self):
        self.dev.schema[1]["property"]["range"].remove("scene")
        with self.assertRaises(ValueError):
            build_scene_command(self.dev, PAYLOAD)

    def test_unsupported_payload(self):
        with self.assertRaises(ValueError):
            build_scene_command(self.dev, "fffffeff" + "ffff" * 5)

    def test_non_light(self):
        self.dev.device_type = "switch"
        with self.assertRaises(ValueError):
            build_scene_command(self.dev, PAYLOAD)

    def test_invalid_dps_id(self):
        self.dev.dps_map["scene_data"] = "256"
        self.assertFalse(supports_scene(self.dev))

    def test_capability_matches_command_validation(self):
        self.assertTrue(supports_scene(self.dev))
        self.dev.schema[2]["mode"] = "ro"
        self.assertFalse(supports_scene(self.dev))
