"""Standalone catalog and effect integration regression tests."""
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

root = Path(__file__).resolve().parents[1] / "custom_components/hass_ledvance"
package = types.ModuleType("_catalog_test")
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
from _catalog_test.scene_catalog import (
    PROFILE, load_catalog, device_profile, builtins_for, resolve_scene, parse_catalog,
)
from _catalog_test.const import KNOWN_PRODUCT_TYPES, KNOWN_PRODUCT_SCENE_PROFILES
from _catalog_test.schema_parser import detect_device_type
from _catalog_test.scene_effects import scene_effects, scene_effect_aliases, legacy_scene_effects, active_effect
import json


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_catalog()
        self.assertEqual(len(self.catalog), 145)
        mapping = {"switch_led": "20", "work_mode": "21", "bright_value": "22",
                   "temp_value": "23", "colour_data": "24", "scene_data": "25"}
        self.device = types.SimpleNamespace(device_type="light", product_id="test-product",
            dps_map=mapping, schema=[{"code": code, "mode": "rw",
                "property": {"range": ["white", "colour", "scene"]}} for code in mapping])
        self.entry = types.SimpleNamespace(id="tuya:1", name=self.catalog[0].name,
                                           payload=self.catalog[0].payload)
        self.storage = types.SimpleNamespace(users=lambda: (), catalog=lambda _: (self.entry,))
        self.coordinator = types.SimpleNamespace(data={"dev": self.device}, scene_storage=self.storage,
                                                 oem_catalog=self.catalog)

    def test_confirmed_neonflex_product(self):
        self.device.product_id = "3auxeyb8jspjtof8"
        self.assertEqual(KNOWN_PRODUCT_TYPES[self.device.product_id], "light")
        self.assertEqual(detect_device_type([], self.device.product_id), "light")
        self.assertEqual(KNOWN_PRODUCT_SCENE_PROFILES[self.device.product_id], PROFILE)
        self.assertEqual(device_profile(self.device), PROFILE)
        self.assertEqual(len(builtins_for(self.coordinator, self.device)), 145)
        self.assertEqual(resolve_scene(self.coordinator, "dev", self.catalog[0].id), self.catalog[0])

    def test_confirmed_product_still_requires_compatible_schema(self):
        self.device.product_id = "3auxeyb8jspjtof8"
        self.device.schema[1]["property"]["range"] = ["white", "colour"]
        self.assertIsNone(device_profile(self.device))
        self.assertEqual(builtins_for(self.coordinator, self.device), ())
        self.device.schema[1]["property"]["range"].append("scene")
        self.device.dps_map["scene_data"] = "51"
        self.assertIsNone(device_profile(self.device))
        self.device.dps_map["scene_data"] = "25"
        self.device.device_type = "switch"
        self.assertIsNone(device_profile(self.device))

    def test_existing_switch_not_enabled(self):
        self.device.product_id = "pq860vo9ib50jhud"
        self.assertEqual(detect_device_type([], self.device.product_id), "switch")
        self.assertIsNone(device_profile(self.device))

    def test_unknown_profile(self):
        self.assertIsNone(device_profile(self.device))
        self.assertEqual(builtins_for(self.coordinator, self.device), ())

    def test_known_profile_and_schema(self):
        with patch.dict("_catalog_test.scene_catalog.KNOWN_PRODUCT_SCENE_PROFILES", {"test-product": PROFILE}):
            self.assertEqual(device_profile(self.device), PROFILE)
            self.assertEqual(builtins_for(self.coordinator, self.device), self.catalog)
            self.device.dps_map["scene_data"] = "51"
            self.assertIsNone(device_profile(self.device))

    def test_resolver_device_gate(self):
        sid = self.catalog[0].id
        self.assertIsNone(resolve_scene(self.coordinator, "dev", sid))
        with patch.dict("_catalog_test.scene_catalog.KNOWN_PRODUCT_SCENE_PROFILES", {"test-product": PROFILE}):
            self.assertEqual(resolve_scene(self.coordinator, "dev", sid), self.catalog[0])
            self.assertIsNone(resolve_scene(self.coordinator, "missing", sid))
        self.assertEqual(resolve_scene(self.coordinator, "dev", "tuya:1"), self.entry)

    def test_legacy_names_and_collision(self):
        old = legacy_scene_effects(self.storage, "dev", ["scene"])
        new = scene_effects(self.storage, "dev", ["scene"], self.catalog)
        self.assertEqual(len(new), 146)
        aliases = scene_effect_aliases(self.storage, "dev", ["scene"], self.catalog)
        for name, effect in old.items():
            self.assertEqual(aliases[name], effect)
        self.assertEqual(active_effect(self.entry.payload, new), "scene")
        self.assertEqual(active_effect(self.entry.payload, new, "tuya:1"), "Tuya - " + self.entry.name)

    def test_language(self):
        p = next(p for p in self.catalog if p.id == "ledvance:mood:07")
        self.assertEqual(p.name_for("de-DE"), p.de)
        self.assertEqual(p.name_for("fr"), p.en)

    def test_invalid_catalog_fails_closed(self):
        raw = json.loads((root / "catalogs/ledvance_oem.json").read_text())
        raw["entries"][0]["payload"] = "bad"
        with self.assertRaises(ValueError):
            parse_catalog(raw)


    def test_oem_localized_names_and_duplicate_suffixes(self):
        en = scene_effects(self.storage, "dev", ["scene"], self.catalog)
        de = scene_effects(self.storage, "dev", ["scene"], self.catalog, language="de")
        aliases = scene_effect_aliases(self.storage, "dev", ["scene"], self.catalog)
        self.assertEqual(de["OEM - Szene - Meereswelle (1)"].id, "ledvance:mood:24")
        self.assertEqual(de["OEM - Szene - Meereswelle (2)"].id, "ledvance:mood:28")
        self.assertEqual(en["OEM - flag - Germany"].id, "ledvance:flag:ff")
        self.assertEqual(de["OEM - Flagge - Deutschland"].id, "ledvance:flag:ff")
        for name, effect in {**en, **de, **legacy_scene_effects(self.storage, "dev", ["scene"], self.catalog)}.items():
            self.assertEqual(aliases[name], effect)
        for mapping in (en, de):
            self.assertEqual(len(mapping), 146)
            self.assertEqual(len({p.id for p in mapping.values()}), 146)
