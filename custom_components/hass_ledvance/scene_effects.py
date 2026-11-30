"""Native effect names and exact payload matching."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .scene_codec import decode_scene
from .scene_validator import is_valid_scene


@dataclass(frozen=True)
class SceneEffect:
    id: str
    name: str
    payload: str


def scene_effects(storage, device_id: str, reserved: list[str]) -> dict[str, SceneEffect]:
    """Build deterministic names, retaining legacy effect names."""
    if storage is None:
        return {}
    entries = [
        SceneEffect(p.id, p.name, p.payload) for p in storage.catalog(device_id)
    ] + [
        SceneEffect(p.id, p.name, p.payload) for p in storage.users()
    ]
    entries = [p for p in entries if is_valid_scene(decode_scene(p.payload))]
    counts = Counter(p.name for p in entries)
    used = set(reserved) | {p.name for p in entries}
    result = {}
    for p in entries:
        name = p.name
        if counts[name] > 1 or name in reserved:
            name = f"{name} [{p.id}]"
            while name in used:
                name += "_"
        used.add(name)
        result[name] = p
    return result


def active_effect(payload: object, effects: dict[str, SceneEffect]) -> str:
    """Return a named effect only if the complete payload matches uniquely."""
    try:
        scene = decode_scene(payload)
    except ValueError:
        return "scene"
    matches = [name for name, effect in effects.items()
               if decode_scene(effect.payload) == scene]
    return matches[0] if len(matches) == 1 else "scene"
