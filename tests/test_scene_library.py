"""Catalog import regression tests, independent of HA."""
import json
from pathlib import Path
import sys
import types
import unittest

root = Path(__file__).resolve().parents[1] / "custom_components/hass_ledvance"
package = types.ModuleType("_scene_library_test")
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
from _scene_library_test.scene_library import import_tuya_catalog, match_presets


class SceneLibraryTests(unittest.TestCase):
    def setUp(self):
        self.catalog = json.loads((Path(__file__).parent / "fixtures/tuya_scene_catalog.json").read_text(encoding="utf-8"))

    def test_real_catalog(self):
        result = import_tuya_catalog(self.catalog)
        self.assertEqual(result.errors, ())
        self.assertEqual(len(result.presets), 42)
        self.assertEqual(len({p.id for p in result.presets}), 42)
        for row, preset in zip(self.catalog[0]["data"], result.presets):
            self.assertEqual(preset.payload, row["sceneData"].lower())
            self.assertEqual(preset.name, row["name"])
            self.assertEqual(preset.id, f'tuya:{row["id"]}')

    def test_header_collision_and_exact_match(self):
        presets = import_tuya_catalog(self.catalog).presets
        self.assertLess(len({p.scene.header for p in presets}), len(presets))
        target = next(p for p in presets if p.name == "Prachtvoll")
        self.assertIn(target, match_presets(target.payload.upper(), presets))
        self.assertEqual(match_presets("074b4b02007802f80226000000004b4b02003303e803e8000000004b4b02007803e8018600000000", presets), ())

    def test_partial_import_and_conflicts(self):
        rows = self.catalog[0]["data"]
        rows.extend([dict(rows[0]), dict(rows[0], name="conflict"),
                     dict(rows[0], id=9999, sceneData="bad"), None])
        result = import_tuya_catalog(self.catalog)
        self.assertEqual(len(result.presets), 42)
        self.assertEqual(len(result.errors), 3)

    def test_optional_metadata(self):
        row = self.catalog[0]["data"][0]
        row.update(icon="https://example.invalid/icon", selectCellBackground="https://example.invalid/bg")
        preset = import_tuya_catalog(self.catalog).presets[0]
        self.assertEqual(preset.icon, row["icon"])
        self.assertEqual(preset.background, row["selectCellBackground"])

    def test_invalid_catalog(self):
        with self.assertRaises(ValueError):
            import_tuya_catalog({})
        self.assertEqual(import_tuya_catalog([{"dpCode": "other"}]).presets, ())
        self.assertEqual(len(import_tuya_catalog([None, {"dpCode": "scene_data"}]).errors), 2)
