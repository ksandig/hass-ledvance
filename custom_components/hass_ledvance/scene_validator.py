"""Authoring policy for observed DP25 scenes, separate from wire decoding.

Importing a scene does not require passing this policy. Unknown values
can be preserved by the codec but should not be authored accidentally.
No device-wide maximum block count has been established.
"""
from __future__ import annotations

from dataclasses import dataclass

from .scene_codec import Scene, Transition


@dataclass(frozen=True)
class ValidationIssue:
    field: str
    message: str
    block_index: int | None = None
    warning: bool = False


def validate_scene(
    scene: Scene, *, max_blocks: int | None = None
) -> tuple[ValidationIssue, ...]:
    """Return authoring issues; indices are zero-based.

    Timing B is opaque. Unequal timing values and mixed transitions
    are allowed. A caller may supply a known device-specific block limit.
    """
    if not isinstance(scene, Scene):
        raise TypeError("expected Scene")
    if max_blocks is not None and (
        isinstance(max_blocks, bool)
        or not isinstance(max_blocks, int)
        or max_blocks < 1
    ):
        raise ValueError("max_blocks must be a positive integer")
    issues: list[ValidationIssue] = []
    if max_blocks is not None and len(scene.blocks) > max_blocks:
        issues.append(ValidationIssue("blocks", f"maximum {max_blocks} blocks"))
    elif len(scene.blocks) > 6:
        issues.append(ValidationIssue(
            "blocks", "more than six blocks not yet verified on Neonflex",
            warning=True,
        ))
    for i, block in enumerate(scene.blocks):
        if block.transition not in (Transition.STATIC, Transition.JUMP, Transition.FADE):
            issues.append(ValidationIssue("transition", "unknown transition type", i))
        if block.transition in (Transition.JUMP, Transition.FADE):
            if not 1 <= block.timing_a <= 100:
                issues.append(ValidationIssue("timing_a", "expected 1..100", i))
        if not 1 <= block.timing_b <= 100:
            issues.append(ValidationIssue(
                "timing_b", "outside observed editor range 1..100", i, True
            ))
        for field, maximum in (
            ("hue", 360), ("saturation", 1000), ("value", 1000),
            ("white_brightness", 1000), ("white_temperature", 1000),
        ):
            if getattr(block, field) > maximum:
                issues.append(ValidationIssue(field, f"expected 0..{maximum}", i))
    return tuple(issues)


def is_valid_scene(scene: Scene, *, max_blocks: int | None = None) -> bool:
    """Warnings do not block authoring; callers should display them."""
    return not any(not issue.warning for issue in validate_scene(
        scene, max_blocks=max_blocks
    ))
