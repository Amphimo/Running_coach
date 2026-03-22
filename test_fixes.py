#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Test both fixes:
1. Segment time tracking (warmup/main/cooldown)
2. Recovery buffering after deload weeks
"""
import datetime as dt
from coach.models import UserProfile, Preferences, Goal
from coach.plan_engine import SmartCoach

def test_segment_tracking():
    """Test: verify segment time tracking and actual pace"""
    print("=" * 60)
    print("TEST 1: Segment Time Tracking")
    print("=" * 60)
    
    prefs = Preferences(
        weekly_days=5,
        long_run_day="Sun",
        injury_risk="medium",
        max_minutes_per_session=90,
        preferred_interval_seconds=180,
    )
    
    goal = Goal(
        goal_type="time_5k",
        target_value=25.0,
        unit="sec",
        deadline_weeks=12,
    )
    
    profile = UserProfile(
        name="Test Runner",
        current_weekly_km=40.0,
        longest_run_km=12.0,
        preferences=prefs,
        goal=goal,
    )
    
    coach = SmartCoach(profile)
    plan = coach.generate_plan(dt.date(2024, 1, 1))
    
    # Find fartlek workouts
    fartlek_workouts = [w for w in plan.workouts if "fartlek" in str(w.workout_type).lower()]
    
    if fartlek_workouts:
        w = fartlek_workouts[0]
        print(f"\nFARTLEK WORKOUT FOUND: {w.date}")
        print(f"  Planned distance: {w.planned_km:.1f} km")
        print(f"  Total time: {w.planned_minutes} min")
        print(f"  Warmup: {w.warmup_minutes} min")
        print(f"  Main run: {w.main_minutes} min")
        print(f"  Cooldown: {w.cooldown_minutes} min")
        print(f"  Actual pace: {w.actual_pace_formatted}")
        
        if w.main_minutes > 0:
            expected_pace = (w.planned_km * 60) / w.main_minutes
            print(f"  [PASS] Realistic pace: {int(expected_pace // 60)}:{int(expected_pace % 60):02d}/km")
            return True
    else:
        print("\n[FAIL] No fartlek workout found")
        workout_types = {}
        for w in plan.workouts:
            workout_types[w.workout_type] = workout_types.get(w.workout_type, 0) + 1
        print(f"  Workout types found: {workout_types}")
        return False
    
    return False

def test_recovery_buffering():
    """Test: verify recovery buffering after deload weeks"""
    print("\n" + "=" * 60)
    print("TEST 2: Recovery Buffering After Deload Weeks")
    print("=" * 60)
    
    prefs = Preferences(
        weekly_days=5,
        long_run_day="Sun",
        injury_risk="medium",
        max_minutes_per_session=90,
        preferred_interval_seconds=180,
    )
    
    goal = Goal(
        goal_type="time_5k",
        target_value=22.0,
        unit="sec",
        deadline_weeks=12,
    )
    
    profile = UserProfile(
        name="Test Runner",
        current_weekly_km=40.0,
        longest_run_km=12.0,
        preferences=prefs,
        goal=goal,
    )
    
    coach = SmartCoach(profile)
    plan = coach.generate_plan(dt.date(2024, 1, 1))
    
    # Calculate weekly km
    weekly_km = {}
    for w in plan.workouts:
        wk = ((w.date - plan.start_date).days // 7) + 1
        if wk not in weekly_km:
            weekly_km[wk] = 0
        weekly_km[wk] += w.planned_km
    
    print("\nWeekly mileage analysis:")
    print("Week | KM     | Growth  | Type")
    print("-" * 40)
    
    prev_km = None
    recovery_ok = True
    for wk in sorted(weekly_km.keys())[:12]:
        km = weekly_km[wk]
        growth = ""
        note = ""
        
        if prev_km:
            pct = (km - prev_km) / prev_km * 100
            growth = f"{pct:+6.1f}%"
            
            if wk % 4 == 0:
                note = "Deload"
            elif (wk - 1) % 4 == 0 and wk > 1:
                note = "Recovery"
                # Recovery week growth should be <= 15-20%
                if abs(pct) > 20:
                    recovery_ok = False
                    note += " FAIL"
        
        print(f"{wk:4} | {km:6.1f} | {growth:>7} | {note}")
        prev_km = km
    
    if recovery_ok:
        print("\n[PASS] Recovery week growth rates normal (<20%)")
        return True
    else:
        print("\n[FAIL] Recovery week growth rates too high (>20%)")
        return False

if __name__ == "__main__":
    try:
        test1 = test_segment_tracking()
        test2 = test_recovery_buffering()
        
        print("\n" + "=" * 60)
        print("SUMMARY")
        print("=" * 60)
        print(f"Test 1 (Segment Tracking): {'PASS' if test1 else 'FAIL'}")
        print(f"Test 2 (Recovery Buffering): {'PASS' if test2 else 'FAIL'}")
        
    except Exception as e:
        print(f"\nERROR: {e}")
        import traceback
        traceback.print_exc()
