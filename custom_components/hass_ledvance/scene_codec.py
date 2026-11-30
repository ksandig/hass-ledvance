"""Lossless codec for the observed LEDVANCE/Tuya DP25 scene format.

Wire format: one header byte, followed by one or more 13-byte blocks.
The header is opaque, not a unique scene identifier. Timing B and the
white-channel fields are preserved without assigning unverified semantics.
This module is independent of Home Assistant and performs no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
import re
import struct

_BLOCK = struct.Struct(">BBBHHHHH")
_HEX = re.compile(r"[0-9a-fA-F]+")


class SceneCodecError(ValueError):
    """Invalid DP25 wire representation."""


class Transition(IntEnum):
    """Observed transition types."""

    STATIC = 0
    JUMP = 1
    FADE = 2


def _uint(name: str, value: int, maximum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SceneCodecError(f"{name} must be an integer")
    if not 0 <= value <= maximum:
        raise SceneCodecError(f"{name} must be in 0..{maximum}")


@dataclass(frozen=True)
class SceneBlock:
    """One block, preserving all wire values, including unknown types."""

    timing_a: int
    timing_b: int
    transition: int
    hue: int
    saturation: int
    value: int
    white_brightness: int
    white_temperature: int

    def __post_init__(self) -> None:
        for name in ("timing_a", "timing_b", "transition"):
            _uint(name, getattr(self, name), 255)
        for name in (
            "hue", "saturation", "value", "white_brightness",
            "white_temperature",
        ):
            _uint(name, getattr(self, name), 65535)

    def to_bytes(self) -> bytes:
        return _BLOCK.pack(
            self.timing_a, self.timing_b, self.transition, self.hue,
            self.saturation, self.value, self.white_brightness,
            self.white_temperature,
        )


@dataclass(frozen=True)
class Scene:
    """A DP25 header and ordered blocks; not a persistent scene ID."""

    header: int
    blocks: tuple[SceneBlock, ...]

    def __post_init__(self) -> None:
        _uint("header", self.header, 255)
        if not isinstance(self.blocks, (tuple, list)):
            raise SceneCodecError("blocks must be a tuple or list")
        blocks = tuple(self.blocks)
        if not blocks or not all(isinstance(b, SceneBlock) for b in blocks):
            raise SceneCodecError("at least one SceneBlock is required")
        object.__setattr__(self, "blocks", blocks)


def decode_scene(payload: str) -> Scene:
    """Decode hexadecimal DP25 without clamping or normalizing fields."""
    if not isinstance(payload, str) or not _HEX.fullmatch(payload):
        raise SceneCodecError("DP25 must be a non-empty hexadecimal string")
    if len(payload) % 2:
        raise SceneCodecError("DP25 must have an even number of hex digits")
    raw = bytes.fromhex(payload)
    if len(raw) < 1 + _BLOCK.size or (len(raw) - 1) % _BLOCK.size:
        raise SceneCodecError("DP25 must contain a header and 13-byte blocks")
    return Scene(
        header=raw[0],
        blocks=tuple(
            SceneBlock(*fields) for fields in _BLOCK.iter_unpack(raw[1:])
        ),
    )


def encode_scene(scene: Scene) -> str:
    """Encode the original wire values to canonical lowercase hexadecimal."""
    if not isinstance(scene, Scene):
        raise SceneCodecError("expected a Scene")
    return (bytes([scene.header]) + b"".join(
        block.to_bytes() for block in scene.blocks
    )).hex()
