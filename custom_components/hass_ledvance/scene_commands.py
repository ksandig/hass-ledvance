"""Scene command construction for the verified scene_data wire format."""
from __future__ import annotations

import json

from .scene_codec import decode_scene, encode_scene
from .scene_validator import is_valid_scene


def build_scene_command(device, payload: str) -> dict:
    """Use schema-derived DPS, never assume all lights use DP25.

    Only the observed scene_data format is supported; scene_data_v2
    must not be assumed compatible without device-specific evidence.
    """
    scene = decode_scene(payload)
    if not is_valid_scene(scene):
        raise ValueError("unsupported scene values")
    ids = scene_dps_ids(device)
    return dict(zip(ids, (True, "scene", encode_scene(scene))))


def scene_dps_ids(device) -> tuple[str, str, str]:
    """Validate schema support consistently across all scene entry points."""
    if device.device_type != "light":
        raise ValueError("device is not a light")
    mapping = device.dps_map
    codes = ("switch_led", "work_mode", "scene_data")
    if any(not mapping.get(code) for code in codes):
        raise ValueError("device does not support verified scene format")
    ids = tuple(str(mapping[code]) for code in codes)
    if len(set(ids)) != 3 or any(not dp.isascii() or not dp.isdigit() or not 1 <= int(dp) <= 255 for dp in ids):
        raise ValueError("invalid scene DPS mapping")
    schema = {row.get("code"): row for row in device.schema if isinstance(row, dict)}
    for code in codes:
        row = schema.get(code, {})
        if str(row.get("mode", "")).lower() not in ("rw", "wo"):
            raise ValueError(f"{code} is not writable")
    prop = schema["work_mode"].get("property", {})
    if isinstance(prop, str):
        prop = json.loads(prop)
    mode_values = prop.get("range") if isinstance(prop, dict) else None
    if not isinstance(mode_values, list) or "scene" not in mode_values:
        raise ValueError("device does not advertise scene mode")
    return ids



def supports_scene(device) -> bool:
    try:
        scene_dps_ids(device)
    except ValueError:
        return False
    return True
