# -*- coding: utf-8 -*-
"""
VDOT Training System - Simple Test
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from coach.vdot_engine import (
    Performance, VDOTCalculator, TrainingZoneCalculator,
    TrainingPlanGenerator
)


def test_basic():
    """基础功能测试"""
    print("=" * 60)
    print("Test 1: VDOT Calculation")
    print("=" * 60)
    
    # Test 1: 10K 55:00
    perf = Performance(distance_km=10.0, time_seconds=3300)
    vdot = VDOTCalculator.calculate_vdot(perf)
    print(f"10K 55:00 -> VDOT: {vdot:.1f}")
    
    # Test 2: Predict times
    time_5k = VDOTCalculator.predict_race_time(vdot, 5.0)
    time_hm = VDOTCalculator.predict_race_time(vdot, 21.0975)
    print(f"Predicted 5K: {time_5k // 60}:{time_5k % 60:02d}")
    print(f"Predicted HM: {time_hm // 3600}:{(time_hm % 3600) // 60:02d}")
    print()
    
    # Test 3: Training zones
    print("=" * 60)
    print("Test 2: Training Zones")
    print("=" * 60)
    zones = TrainingZoneCalculator.calculate_zones(vdot)
    for zone_name, zone in zones.items():
        pace_min = f"{zone.pace_min // 60}:{zone.pace_min % 60:02d}"
        pace_max = f"{zone.pace_max // 60}:{zone.pace_max % 60:02d}"
        print(f"{zone.name:12} {pace_min}-{pace_max}/km  RPE={zone.rpe}")
    print()
    
    # Test 4: Generate plan
    print("=" * 60)
    print("Test 3: Generate Training Plan")
    print("=" * 60)
    
    generator = TrainingPlanGenerator(
        current_performance=perf,
        goal_distance=21.0975,
        goal_time=6600
    )
    
    plans = generator.generate_plan(weeks=12, weekly_days=4)
    
    print(f"Current VDOT: {generator.current_vdot:.1f}")
    print(f"Target VDOT: {generator.target_vdot:.1f}")
    print(f"Total weeks: {len(plans)}")
    print()
    
    # Print week 1
    week1 = plans[0]
    print(f"Week 1 ({week1.phase.value}):")
    print(f"  Volume: {week1.total_distance} km")
    print(f"  Duration: {week1.total_duration} min")
    print(f"  Workouts:")
    for w in week1.workouts:
        print(f"    - {w['description']}: {w['distance_km']}km @ {w['pace_min_per_km']}/km")
    print()
    
    print("=" * 60)
    print("All tests passed!")
    print("=" * 60)


if __name__ == "__main__":
    try:
        test_basic()
        print("\nSystem is ready to use!")
    except Exception as e:
        print(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
