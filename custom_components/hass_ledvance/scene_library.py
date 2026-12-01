"""Import device-fit Tuya scene catalogs without network or HA dependencies."""
from __future__ import annotations

from dataclasses import dataclass

from .scene_codec import Scene, SceneCodecError, decode_scene, encode_scene


@dataclass(frozen=True)
class Preset:
    id: str
    name: str
    scene: Scene
    source: str
    category: str = ""
    category_key: str = ""
    scene_num: str = ""
    icon: str = ""
    background: str = ""

    @property
    def payload(self) -> str:
        return encode_scene(self.scene)


@dataclass(frozen=True)
class ImportResult:
    presets: tuple[Preset, ...]
    errors: tuple[str, ...]


def _optional_text(row: dict, key: str) -> str:
    value = row.get(key)
    return value if isinstance(value, str) else ""


def import_tuya_catalog(data: object) -> ImportResult:
    """Parse queryFitSceneList result; retain valid entries and report failures.

    IDs are namespaced upstream IDs, not DP25 headers or localized names.
    This parser does not fetch resources, apply scenes or validate authoring rules.
    """
    if not isinstance(data, list):
        raise ValueError("catalog must be a list of plates")
    presets: dict[str, Preset] = {}
    errors: list[str] = []
    for p, plate in enumerate(data):
        if not isinstance(plate, dict):
            errors.append(f"plate {p}: expected object")
            continue
        if plate.get("dpCode") != "scene_data":
            continue
        rows = plate.get("data")
        if not isinstance(rows, list):
            errors.append(f"plate {p}: expected data list")
            continue
        for i, row in enumerate(rows):
            try:
                if not isinstance(row, dict):
                    raise ValueError("expected object")
                upstream_id = row.get("id")
                if isinstance(upstream_id, bool) or not isinstance(upstream_id, int) or upstream_id < 0:
                    raise ValueError("invalid upstream ID")
                name = row.get("name")
                if not isinstance(name, str) or not name.strip():
                    raise ValueError("missing name")
                preset = Preset(
                    id=f"tuya:{upstream_id}", name=name,
                    scene=decode_scene(row.get("sceneData")), source="tuya",
                    category=_optional_text(row, "plateName") or _optional_text(plate, "plateName"),
                    category_key=_optional_text(row, "plateKey"),
                    scene_num=_optional_text(row, "sceneNum"),
                    icon=_optional_text(row, "icon"),
                    background=_optional_text(row, "selectCellBackground"),
                )
                if preset.id in presets:
                    if presets[preset.id] != preset:
                        raise ValueError("conflicting duplicate upstream ID")
                    continue
                presets[preset.id] = preset
            except (ValueError, SceneCodecError) as exc:
                errors.append(f"plate {p}, row {i}: {exc}")
    return ImportResult(tuple(presets.values()), tuple(errors))


def match_presets(payload: str, presets: tuple[Preset, ...]) -> tuple[Preset, ...]:
    """Match complete decoded payload, retaining ambiguous matches."""
    scene = decode_scene(payload)
    return tuple(preset for preset in presets if preset.scene == scene)
