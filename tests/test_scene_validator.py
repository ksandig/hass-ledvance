"""Authoring policy tests without Home Assistant dependencies."""
from dataclasses import replace
import importlib.util
from pathlib import Path
import sys
import types
import unittest

root = Path(__file__).resolve().parents[1] / "custom_components/hass_ledvance"
package = types.ModuleType("_scene_validation_test")
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
from _scene_validation_test.scene_codec import Scene, SceneBlock, decode_scene, encode_scene
from _scene_validation_test.scene_validator import validate_scene, is_valid_scene


class SceneValidatorTests(unittest.TestCase):
    def setUp(self):
        self.block = SceneBlock(15, 45, 2, 240, 1000, 350, 0, 0)

    def test_mixed_and_independent_timing(self):
        scene = Scene(4, (self.block, replace(self.block, timing_a=90, transition=1)))
        self.assertEqual(validate_scene(scene), ())
        self.assertTrue(is_valid_scene(scene))

    def test_static_white(self):
        self.assertTrue(is_valid_scene(decode_scene("010d0d0000000000000003e801f4")))

    def test_unknown_preserved_but_not_authorable(self):
        scene = Scene(4, (replace(self.block, transition=255),))
        self.assertEqual(decode_scene(encode_scene(scene)), scene)
        self.assertFalse(is_valid_scene(scene))

    def test_semantic_bounds(self):
        for field, value in (("hue", 361), ("saturation", 1001),
                             ("value", 1001), ("white_brightness", 1001),
                             ("white_temperature", 1001), ("timing_a", 0),
                             ("timing_a", 101)):
            with self.subTest(field=field, value=value):
                issues = validate_scene(Scene(4, (replace(self.block, **{field: value}),)))
                self.assertEqual(issues[0].field, field)
                self.assertEqual(issues[0].block_index, 0)
                self.assertFalse(issues[0].warning)

    def test_opaque_timing_b_warning(self):
        scene = Scene(4, (replace(self.block, timing_b=255),))
        self.assertTrue(is_valid_scene(scene))
        self.assertTrue(validate_scene(scene)[0].warning)

    def test_block_count_requires_an_explicit_limit(self):
        for count in (6, 7, 8, 9):
            with self.subTest(count=count):
                scene = Scene(4, (self.block,) * count)
                self.assertEqual(validate_scene(scene), ())
                self.assertTrue(is_valid_scene(scene))
                issues = validate_scene(scene, max_blocks=8)
                if count <= 8:
                    self.assertEqual(issues, ())
                else:
                    self.assertEqual(len(issues), 1)
                    self.assertEqual(issues[0].field, "blocks")
                    self.assertFalse(issues[0].warning)
                self.assertEqual(is_valid_scene(scene, max_blocks=8), count <= 8)

    def test_invalid_limit(self):
        for limit in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                validate_scene(Scene(4, (self.block,)), max_blocks=limit)
