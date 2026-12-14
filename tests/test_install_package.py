"""Verify the installed directory, without importing development-tree modules."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "custom_components" / "hass_ledvance"

CHECK = r"""
import hashlib
import json
from pathlib import Path
from collections import Counter
import sys
import types

root = Path.cwd() / "custom_components" / "hass_ledvance"
assert root.is_dir()
# Load the actual production catalog and codec from the installed directory,
# without starting HA, making network requests or using source-tree fixtures.
package = types.ModuleType("_installed_ledvance")
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
from _installed_ledvance import scene_catalog, scene_codec, scene_validator
for module in (scene_catalog, scene_codec, scene_validator):
    assert Path(module.__file__).resolve().is_relative_to(root.resolve())
catalog = scene_catalog.load_catalog()
assert len(catalog) == 145
assert Counter(s.category for s in catalog) == {"flag": 103, "mood": 42}
rows = "\n".join("|".join((s.id, s.category, s.en, s.de, s.payload)) for s in catalog)
assert hashlib.sha256(rows.encode("utf-8")).hexdigest() == "ed9d7f4e921aa350e1a478bfdc81782ead146f0d6c9bda4825a2c32b48a9757d"
for scene in catalog:
    assert scene.en.strip() and scene.de.strip()
    decoded = scene_codec.decode_scene(scene.payload)
    assert scene_codec.encode_scene(decoded) == scene.payload
    assert not scene_validator.validate_scene(decoded)
manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
assert manifest["domain"] == "hass_ledvance"
assert manifest["config_flow"] is True
assert manifest["version"]
assert "websocket_api" in manifest["dependencies"]
assert set(manifest["requirements"]) == {"pycryptodome>=3.17", "tinytuya>=1.17.4"}
for filename in ("strings.json", "translations/de.json", "translations/en.json"):
    data = json.loads((root / filename).read_text(encoding="utf-8"))
    assert isinstance(data, dict) and data
for filename in ("__init__.py", "config_flow.py", "services.yaml", "brand/icon.png",
                 "brand/logo.png", "LICENSE"):
    assert (root / filename).stat().st_size > 0
assert "MIT License" in (root / "LICENSE").read_text(encoding="utf-8")
assert "public domain" in (root / "textbook_rsa.py").read_text(encoding="utf-8")
card = (root / "www/lovelace-ledvance-lights.js").read_bytes()
assert len(card) == 120451
assert hashlib.sha256(card).hexdigest() == "dea278671cbfabb1b71bb616f82268ff5b8a80cb4008edc78009536d04b7d3f8"
assert b"ledvance-lights-card" in card
assert b"@license" in card
assert not list(root.rglob("__pycache__"))
print("Installed package: 145 OEM scenes, canonical fingerprint, manifest, translations and licenses OK")
"""


class InstalledPackageTests(unittest.TestCase):
    def test_isolated_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "custom_components" / "hass_ledvance"
            shutil.copytree(SOURCE, destination, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            self.assertEqual((destination / "LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes())
            self.assertEqual(
                hashlib.sha256((destination / "catalogs/ledvance_oem.json").read_bytes()).digest(),
                hashlib.sha256((SOURCE / "catalogs/ledvance_oem.json").read_bytes()).digest(),
            )
            subprocess.run([sys.executable, "-I", "-B", "-c", CHECK], cwd=tmp, check=True,
                           timeout=60)


if __name__ == "__main__":
    unittest.main()
