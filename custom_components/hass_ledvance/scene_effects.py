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


def legacy_scene_effects(storage, device_id: str, reserved: list[str], builtins=()) -> dict[str, SceneEffect]:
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
    # Preserve the complete legacy mapping before adding OEM names.
    for p in builtins:
        name = f"LEDVANCE {p.name} [{p.id}]"
        while name in used:
            name += "_"
        used.add(name)
        result[name] = SceneEffect(p.id, p.name, p.payload)
    return result


def _localized_effect_maps(storage, device_id: str, reserved: list[str], builtins=()):
    """Generate both locales together; never shadow a legacy or other locale alias."""
    legacy = legacy_scene_effects(storage, device_id, reserved, builtins)
    entries = {p.id: p for p in legacy.values()}
    builtin_by_id = {p.id: p for p in builtins}
    owners = {name: p.id for name, p in legacy.items()}
    owners.update({name: None for name in reserved})
    maps = {}
    for language in ("en", "de"):
        bases = {}
        for sid, p in entries.items():
            builtin = builtin_by_id.get(sid)
            if builtin is not None:
                prefix = ("OEM - Flagge" if language == "de" else "OEM - flag") if builtin.category == "flag" else ("OEM - Szene" if language == "de" else "OEM - scene")
                label = builtin.name_for(language)
            else:
                prefix = ("Eigene" if language == "de" else "custom") if sid.startswith("user:") else "Tuya"
                label = p.name
            bases[sid] = f"{prefix} - {label}"
        counts = Counter(bases.values())
        result = {}
        # Reserve all natural names, even those which need collision suffixes.
        natural = set(bases.values())
        for sid in sorted(entries):
            base = bases[sid]
            name = base
            if counts[base] > 1:
                if sid in builtin_by_id:
                    siblings = sorted(k for k, v in bases.items() if v == base)
                    name = f"{base} ({siblings.index(sid) + 1})"
                else:
                    name = f"{base} [{sid}]"
            if (name in owners and owners[name] != sid) or (name != base and name in natural):
                name = f"{base} [{sid}]"
                while (name in owners and owners[name] != sid) or name in natural:
                    name += "_"
            owners[name] = sid
            result[name] = entries[sid]
        # Preserve source order for display (not allocation order).
        by_id = {p.id: name for name, p in result.items()}
        maps[language] = {by_id[sid]: p for sid, p in entries.items()}
    return legacy, maps


def scene_effects(storage, device_id: str, reserved: list[str], builtins=(), *, language="en") -> dict[str, SceneEffect]:
    """Canonical native names only, never command aliases."""
    _, maps = _localized_effect_maps(storage, device_id, reserved, builtins)
    lang = "de" if language.lower().replace("_", "-").split("-")[0] == "de" else "en"
    return maps[lang]


def scene_effect_aliases(storage, device_id: str, reserved: list[str], builtins=()) -> dict[str, SceneEffect]:
    """Accept B02/0.4.2 names and both supported locales without duplicate UI entries."""
    legacy, maps = _localized_effect_maps(storage, device_id, reserved, builtins)
    return {**legacy, **maps["en"], **maps["de"]}


def active_effect(payload: object, effects: dict[str, SceneEffect], preferred_id: str | None = None) -> str:
    """Return a named effect only if the complete payload matches uniquely."""
    try:
        scene = decode_scene(payload)
    except ValueError:
        return "scene"
    matches = [name for name, effect in effects.items()
               if decode_scene(effect.payload) == scene]
    if preferred_id is not None:
        preferred = [name for name in matches if effects[name].id == preferred_id]
        if len(preferred) == 1:
            return preferred[0]
    return matches[0] if len(matches) == 1 else "scene"

class SceneIdentity:
    """Runtime-only selection, separate from the observed device payload."""
    def __init__(self):
        self.confirmed: dict[str, tuple[str, str]] = {}
        self.pending: dict[str, tuple[str, str]] = {}

    def accepted(self, device_id, scene_id, payload, *, lan):
        self.pending.pop(device_id, None)
        self.confirmed.pop(device_id, None)
        if scene_id is not None and payload is not None:
            (self.confirmed if lan else self.pending)[device_id] = (scene_id, payload.lower())

    def observe(self, device_id, device):
        if not device.is_online:
            return
        mapping = device.dps_map
        mode = device.dps.get(str(mapping.get("work_mode")))
        raw = device.dps.get(str(mapping.get("scene_data")))
        on = device.dps.get(str(mapping.get("switch_led")))
        if mode is None or raw is None or on is None:
            return
        payload = raw.lower() if isinstance(raw, str) else None
        known = self.confirmed.get(device_id)
        if known and (mode != "scene" or payload != known[1]):
            self.confirmed.pop(device_id, None)
        pending = self.pending.pop(device_id, None)
        if pending and mode == "scene" and on is True and payload == pending[1]:
            self.confirmed[device_id] = pending

    def preferred(self, device_id, effects, raw):
        known = self.confirmed.get(device_id)
        if known is None:
            return None
        sid, payload = known
        if not any(e.id == sid and e.payload.lower() == payload for e in effects.values()):
            self.confirmed.pop(device_id, None)
            return None
        return sid if isinstance(raw, str) and raw.lower() == payload else None
