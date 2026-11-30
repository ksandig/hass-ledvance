"""Standalone DP25 codec tests; no Home Assistant installation required."""
import importlib.util
from pathlib import Path
import sys
import unittest

path = Path(__file__).resolve().parents[1] / "custom_components/hass_ledvance/scene_codec.py"
spec = importlib.util.spec_from_file_location("_dp25_codec_test", path)
codec = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = codec
spec.loader.exec_module(codec)

FIXTURES = {
    "Lesen": "010d0d0000000000000003e801f4",
    "Arbeiten": "020d0d0000000000000003e803e8",
    "Zauberwald": "074b4b02007802f80226000000004b4b02003303e803e8000000004b4b02007803e8018600000000",
    "Prachtvoll": "07464602000003e803e800000000464602007803e803e80000000046460200f003e803e800000000464602003d03e803e80000000046460200ae03e803e800000000464602011303e803e800000000",
    "mixed": "040f0f01000003e8015e000000000f0f0200e703e8015e00000000",
    "timing": "040f2d02000003e8015e000000000f2d0200e703e8015e00000000",
}


class SceneCodecTests(unittest.TestCase):
    def test_roundtrip(self):
        for name, payload in FIXTURES.items():
            with self.subTest(name=name):
                self.assertEqual(codec.encode_scene(codec.decode_scene(payload)), payload)
                self.assertEqual(codec.decode_scene(payload.upper()), codec.decode_scene(payload))

    def test_static_white(self):
        block = codec.decode_scene(FIXTURES["Lesen"]).blocks[0]
        self.assertEqual((block.transition, block.white_brightness,
                          block.white_temperature), (0, 1000, 500))
        self.assertEqual(codec.decode_scene(FIXTURES["Arbeiten"]).blocks[0].white_temperature, 1000)

    def test_mixed_transition(self):
        scene = codec.decode_scene(FIXTURES["mixed"])
        self.assertEqual(scene.header, 4)
        self.assertEqual([b.transition for b in scene.blocks], [1, 2])
        self.assertEqual([b.hue for b in scene.blocks], [0, 231])
        self.assertEqual([b.value for b in scene.blocks], [350, 350])

    def test_independent_timing(self):
        scene = codec.decode_scene(FIXTURES["timing"])
        self.assertEqual([(b.timing_a, b.timing_b) for b in scene.blocks], [(15, 45)] * 2)

    def test_header_collision(self):
        a = codec.decode_scene(FIXTURES["Zauberwald"])
        b = codec.decode_scene(FIXTURES["Prachtvoll"])
        self.assertEqual(a.header, b.header)
        self.assertNotEqual(a, b)
        self.assertEqual((len(a.blocks), len(b.blocks)), (3, 6))

    def test_unknown_wire_values_preserved(self):
        payload = "fffffeff" + "ffff" * 5
        self.assertEqual(codec.encode_scene(codec.decode_scene(payload)), payload)

    def test_malformed(self):
        for payload in ("", "00", "000", "GG", "00 " + "00"*13, "00"*15, None):
            with self.subTest(payload=payload):
                with self.assertRaises(codec.SceneCodecError):
                    codec.decode_scene(payload)

    def test_out_of_wire_range(self):
        for value in (-1, 256, True, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(codec.SceneCodecError):
                    codec.SceneBlock(value, 50, 2, 0, 1000, 350, 0, 0)

    def test_empty_scene(self):
        with self.assertRaises(codec.SceneCodecError):
            codec.Scene(4, ())


if __name__ == "__main__":
    unittest.main()
