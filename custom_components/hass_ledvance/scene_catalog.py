"""Immutable bundled OEM presets; explicit per-product compatibility."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import logging

from .scene_codec import decode_scene, encode_scene
from .scene_validator import validate_scene
from .scene_commands import supports_scene

_LOGGER = logging.getLogger(__name__)
PROFILE = "ledvance-standard-dp25-rgbw-v1"
# Only add product IDs after confirming the product and scene format.
PRODUCT_PROFILES: dict[str, str] = {}
_MAPPING = {"switch_led": "20", "work_mode": "21", "bright_value": "22",
            "temp_value": "23", "colour_data": "24", "scene_data": "25"}


@dataclass(frozen=True)
class BuiltinScene:
    id: str
    category: str
    en: str
    de: str
    payload: str

    def name_for(self, language: str = "en") -> str:
        return self.de if language.lower().replace("_", "-").split("-")[0] == "de" else self.en

    @property
    def name(self) -> str:
        return self.en


def parse_catalog(raw: object) -> tuple[BuiltinScene, ...]:
    if not isinstance(raw, dict) or raw.get("schema") != 1 or raw.get("profile") != PROFILE:
        raise ValueError("Unsupported OEM catalog")
    rows = raw.get("entries")
    if not isinstance(rows, list) or len(rows) != 145:
        raise ValueError("Incomplete OEM catalog")
    result = []
    ids = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("source") != "builtin":
            raise ValueError("Invalid OEM entry")
        category = row["category"]
        names = row["names"]
        payload = row["payload"]
        scene = decode_scene(payload)
        sid = row["id"]
        if category not in ("flag", "mood") or sid != f"ledvance:{category}:{scene.header:02x}" or sid in ids:
            raise ValueError("Invalid OEM identity")
        if not isinstance(names, dict) or any(not isinstance(names.get(k), str) or not names[k].strip() for k in ("en", "de")):
            raise ValueError("Invalid OEM labels")
        if encode_scene(scene) != payload or validate_scene(scene):
            raise ValueError("Invalid OEM payload")
        ids.add(sid)
        result.append(BuiltinScene(sid, category, names["en"], names["de"], payload))
    expected = {*(f"ledvance:flag:{h:02x}" for h in range(0x99, 0x100)),
                *(f"ledvance:mood:{h:02x}" for h in (*range(4), *range(6, 44)))}
    if ids != expected:
        raise ValueError("Unexpected OEM catalog inventory")
    return tuple(result)


def load_catalog() -> tuple[BuiltinScene, ...]:
    """Run in executor; fail closed without disabling existing scene sources."""
    try:
        path = Path(__file__).parent / "catalogs" / "ledvance_oem.json"
        return parse_catalog(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        _LOGGER.warning("Bundled OEM catalog unavailable: %s", type(exc).__name__)
        return ()


def device_profile(device) -> str | None:
    if device is None or getattr(device, "device_type", None) != "light":
        return None
    if PRODUCT_PROFILES.get(getattr(device, "product_id", None)) != PROFILE:
        return None
    if not supports_scene(device):
        return None
    if any(str(device.dps_map.get(k)) != v for k, v in _MAPPING.items()):
        return None
    return PROFILE


def builtins_for(coordinator, device) -> tuple[BuiltinScene, ...]:
    if device_profile(device) != PROFILE:
        return ()
    return getattr(coordinator, "oem_catalog", ())


def resolve_scene(coordinator, device_id: str, scene_id: str):
    storage = coordinator.scene_storage
    device = (getattr(coordinator, "data", None) or {}).get(device_id)
    return next((s for s in (*storage.users(), *storage.catalog(device_id),
                             *builtins_for(coordinator, device)) if s.id == scene_id), None)
