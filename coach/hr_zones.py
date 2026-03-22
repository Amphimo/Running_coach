from typing import Optional, Tuple

from .models import HRZones, WearableHR


def _fmt_range(r: Optional[Tuple[int, int]]) -> Optional[str]:
    if not r:
        return None
    lo, hi = r
    return f"{lo}-{hi} bpm"


def compute_hr_zones(w: WearableHR) -> HRZones:
    if w.hr_lthr and w.hr_lthr > 0:
        l = w.hr_lthr
        z1 = (int(round(0.75 * l)), int(round(0.85 * l)))
        z2 = (int(round(0.85 * l)), int(round(0.89 * l)))
        z3 = (int(round(0.90 * l)), int(round(0.94 * l)))
        z4 = (int(round(0.95 * l)), int(round(1.00 * l)))
        z5 = (int(round(1.01 * l)), int(round(1.08 * l)))
        return HRZones(z1, z2, z3, z4, z5, method="lthr")

    if w.hr_max and w.hr_rest and w.hr_max > w.hr_rest:
        hrmax, hrrest = w.hr_max, w.hr_rest
        hrr = hrmax - hrrest

        def karv(a, b):
            return (int(round(hrrest + a * hrr)), int(round(hrrest + b * hrr)))

        z1 = karv(0.50, 0.60)
        z2 = karv(0.60, 0.70)
        z3 = karv(0.70, 0.80)
        z4 = karv(0.80, 0.90)
        z5 = karv(0.90, 0.97)
        return HRZones(z1, z2, z3, z4, z5, method="hrr")

    if w.hr_max and w.hr_max > 0:
        hrmax = w.hr_max

        def pct(a, b):
            return (int(round(a * hrmax)), int(round(b * hrmax)))

        z1 = pct(0.60, 0.70)
        z2 = pct(0.70, 0.80)
        z3 = pct(0.80, 0.87)
        z4 = pct(0.87, 0.93)
        z5 = pct(0.93, 0.98)
        return HRZones(z1, z2, z3, z4, z5, method="hrmax")

    return HRZones(method="none")


def zone_hr_text(zones: HRZones, zone: str) -> Optional[str]:
    if "-" in zone and zone.startswith("Z"):
        start_name, end_name = zone.split("-", 1)
        start = getattr(zones, start_name.lower(), None)
        end = getattr(zones, end_name.lower(), None)
        if start and end:
            return _fmt_range((start[0], end[1]))

    m = {
        "Z1": zones.z1,
        "Z2": zones.z2,
        "Z3": zones.z3,
        "Z4": zones.z4,
        "Z5": zones.z5,
    }.get(zone)
    return _fmt_range(m)
