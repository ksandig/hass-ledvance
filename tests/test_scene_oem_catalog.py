"""Validate bundled technical scene data with the production codec and policy."""
import hashlib
import json
from pathlib import Path
import sys
import types
import unittest

root = Path(__file__).resolve().parents[1] / "custom_components/hass_ledvance"
package = types.ModuleType("_oem_catalog_test")
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
from _oem_catalog_test.scene_codec import decode_scene, encode_scene
from _oem_catalog_test.scene_validator import validate_scene

CATALOG = json.loads((root / "catalogs/ledvance_oem.json").read_text(encoding="utf-8"))
ENTRIES = CATALOG["entries"]


class BundledOemCatalogTests(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(CATALOG["schema"], 1)
        self.assertEqual(CATALOG["profile"], "ledvance-standard-dp25-rgbw-v1")
        self.assertEqual(len(ENTRIES), 145)
        expected = {
            *(f"ledvance:flag:{h:02x}" for h in range(0x99, 0x100)),
            *(f"ledvance:mood:{h:02x}" for h in (*range(4), *range(6, 44))),
        }
        self.assertEqual({e["id"] for e in ENTRIES}, expected)

    def test_exact_data_fingerprint(self):
        rows = "\n".join("|".join((e["id"], e["category"], e["names"]["en"],
                                  e["names"]["de"], e["payload"])) for e in ENTRIES)
        self.assertEqual(hashlib.sha256(rows.encode("utf-8")).hexdigest(),
                         "ed9d7f4e921aa350e1a478bfdc81782ead146f0d6c9bda4825a2c32b48a9757d")

    def test_roundtrip_and_validation(self):
        for e in ENTRIES:
            with self.subTest(scene=e["id"]):
                self.assertEqual(set(e), {"id", "source", "category", "names", "payload"})
                self.assertEqual(e["source"], "builtin")
                self.assertEqual(set(e["names"]), {"en", "de"})
                self.assertTrue(all(isinstance(n, str) and n.strip() for n in e["names"].values()))
                scene = decode_scene(e["payload"])
                self.assertEqual(e["id"], f"ledvance:{e['category']}:{scene.header:02x}")
                self.assertEqual(encode_scene(scene), e["payload"])
                self.assertEqual(validate_scene(scene), ())
                if e["category"] == "flag":
                    self.assertTrue(all((b.timing_a, b.timing_b, b.transition,
                                         b.white_brightness, b.white_temperature)
                                        == (75, 75, 1, 0, 0) for b in scene.blocks))

    def test_static_source_values_preserved(self):
        for e in ENTRIES:
            if e["id"] in {f"ledvance:mood:{h:02x}" for h in range(4)}:
                block = decode_scene(e["payload"]).blocks[0]
                self.assertEqual((block.timing_a, block.timing_b, block.transition), (14, 13, 0))

    def test_duplicate_display_names_keep_separate_ids(self):
        waves = [e for e in ENTRIES if e["names"]["de"] == "Meereswelle"]
        self.assertEqual({e["id"] for e in waves}, {"ledvance:mood:24", "ledvance:mood:28"})
        self.assertEqual(len({e["payload"] for e in waves}), 2)
