#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Verify full 24-week plan growth pattern"""
import datetime as dt
from coach.models import UserProfile, Preferences, Goal
from coach.plan_engine import SmartCoach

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
    deadline_weeks=24,
)

profile = UserProfile(
    name="Test Runner",
    current_weekly_km=40.0,
    longest_run_km=12.0,
    preferences=prefs,
    goal=goal,
)

coach = SmartCoach(profile)
plan = coach.generate_plan(dt.date(2026, 3, 20))

# Calculate weekly km
weekly_km = {}
for w in plan.workouts:
    wk = ((w.date - plan.start_date).days // 7) + 1
    if wk not in weekly_km:
        weekly_km[wk] = 0
    weekly_km[wk] += w.planned_km

print("24-WEEK PROGRESSION ANALYSIS")
print("=" * 55)
print("Week | KM     | Growth  | Peak  | Type")
print("-" * 55)

prev_km = None
max_weekly = 0
for wk in sorted(weekly_km.keys()):
    km = weekly_km[wk]
    growth = ""
    peak_mark = ""
    note = ""
    
    if prev_km:
        pct = (km - prev_km) / prev_km * 100
        growth = f"{pct:+6.1f}%"
    
    if km > max_weekly:
        max_weekly = km
        peak_mark = "*PEAK"
    
    if wk % 4 == 0:
        note = "DELOAD"
    elif (wk - 1) % 4 == 0 and wk > 1:
        note = "RECOVERY"
    
    print(f"{wk:4} | {km:6.1f} | {growth:>7} | {peak_mark:>6} | {note}")
    prev_km = km

print("-" * 55)
print(f"Final weekly km: {weekly_km.get(24, 0):.1f}")
print(f"Peak weekly km: {max_weekly:.1f}")
print(f"Increase from start to peak: {(max_weekly - 40.0) / 40.0 * 100:.1f}%")
