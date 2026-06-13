from __future__ import annotations

"""Shared structural planning thresholds for V2.

Medium aerobic support should be interpreted as a spectrum rather than a
binary pass/fail rule. A moderate-volume runner can have meaningful aerobic
support below an ideal 10 km target, and validator/adjuster disagreements
appear when each module hardcodes its own threshold. This module centralizes
those definitions so builder, validator, reviewer, and adjuster can speak the
same structural language.
"""

MEDIUM_SUPPORT_RATIO_MIN = 0.20
MEDIUM_SUPPORT_RATIO_TARGET = (0.22, 0.26)
MEDIUM_SUPPORT_SOFT_MIN_KM = 8.0
MEDIUM_SUPPORT_STRONG_KM = 10.0

__all__ = [
    "MEDIUM_SUPPORT_RATIO_MIN",
    "MEDIUM_SUPPORT_RATIO_TARGET",
    "MEDIUM_SUPPORT_SOFT_MIN_KM",
    "MEDIUM_SUPPORT_STRONG_KM",
    "classify_medium_support_distance",
    "resolve_medium_support_bounds",
]


def resolve_medium_support_bounds(weekly_volume_km: float) -> tuple[float, float, float]:
    """Return strong minimum and target band for medium aerobic support."""

    strong_min = max(MEDIUM_SUPPORT_STRONG_KM, weekly_volume_km * MEDIUM_SUPPORT_RATIO_MIN)
    target_min = max(MEDIUM_SUPPORT_SOFT_MIN_KM, weekly_volume_km * MEDIUM_SUPPORT_RATIO_TARGET[0])
    target_max = weekly_volume_km * MEDIUM_SUPPORT_RATIO_TARGET[1]
    return strong_min, target_min, target_max


def classify_medium_support_distance(distance_km: float, weekly_volume_km: float) -> str:
    """Classify medium support as weak, acceptable, or strong.

    Strong support satisfies the main structural target.
    Acceptable support is below the ideal target but still meaningful enough
    for moderate-volume runners.
    Weak support is too short to carry the intended aerobic-support role.
    """

    strong_min, _, _ = resolve_medium_support_bounds(weekly_volume_km)
    if distance_km >= strong_min:
        return "strong"
    if distance_km >= MEDIUM_SUPPORT_SOFT_MIN_KM:
        return "acceptable"
    return "weak"
