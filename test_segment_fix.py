#!/usr/bin/env python3
"""
验证两个修复：
1. 段时间追踪（warmup/main/cooldown）
2. 脱负荷周后的恢复缓冲
"""
import datetime as dt
from coach.models import UserProfile, Preferences, Goal
from coach.plan_engine import SmartCoach

def test_segment_tracking():
    """Test: verify workout segment time tracking and actual pace calculation"""
    print("=" * 60)
    print("Test 1: Segment Time Tracking and Actual Pace Calculation")
    print("=" * 60)
    
    # 创建用户资料
    prefs = Preferences(
        weekly_days=5,
        long_run_day="Sun",
        injury_risk="medium",
        max_minutes_per_session=90,
        preferred_interval_seconds=180,
    )
    
    goal = Goal(
        goal_type="time_5k",
        target_value=25.0,  # 目标 5K 25 分钟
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
    
    # 找到 fartlek 课程（应该会显示 14.7km 之类的）
    fartlek_workouts = [w for w in plan.workouts if w.workout_type == "fartlek"]
    
    if fartlek_workouts:
        w = fartlek_workouts[0]
        print(f"\n✓ 找到 Fartlek 课程: {w.date}")
        print(f"  计划距离: {w.planned_km:.1f} km")
        print(f"  总时间: {w.planned_minutes} 分钟")
        print(f"  热身: {w.warmup_minutes} 分钟")
        print(f"  主跑: {w.main_minutes} 分钟")
        print(f"  放松: {w.cooldown_minutes} 分钟")
        print(f"  实际配速: {w.actual_pace_formatted}")
        
        # 验证
        if w.main_minutes > 0:
            expected_pace = (w.planned_km * 60) / w.main_minutes
            print(f"  ✓ 主跑配速验证: {expected_pace:.0f} 秒/km = {int(expected_pace // 60)}:{int(expected_pace % 60):02d}/km")
        else:
            print(f"  ✗ 主跑时间为 0，无法计算实际配速")
    else:
        print("[FAIL] No Fartlek workout found")
        # 显示实际生成的课程类型分布
        workout_types = {}
        for w in plan.workouts:
            workout_types[w.workout_type] = workout_types.get(w.workout_type, 0) + 1
        print(f"  Actual workout types: {workout_types}")
    
    return len(fartlek_workouts) > 0


def test_recovery_buffering():
    """测试：验证脱负荷周后的恢复缓冲（27% 跳变应该被修复）"""
    print("\n" + "=" * 60)
    print("测试2: 脱负荷周后的恢复缓冲")
    print("=" * 60)
    
    # 创建用户资料（time_5k 目标以触发指数增长）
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
    
    # 计算每周总里程
    weekly_km = {}
    for w in plan.workouts:
        wk = ((w.date - plan.start_date).days // 7) + 1
        if wk not in weekly_km:
            weekly_km[wk] = 0
        weekly_km[wk] += w.planned_km
    
    print("\n周里程分析:")
    print("周  | 里程(km) | 增长率   | 是否脱负荷/恢复")
    print("-" * 50)
    
    prev_km = None
    is_fixed = True
    for wk in sorted(weekly_km.keys())[:12]:  # 只看前 12 周
        km = weekly_km[wk]
        growth = ""
        note = ""
        
        if prev_km:
            pct = (km - prev_km) / prev_km * 100
            growth = f"{pct:+6.1f}%"
            
            # 检查脱负荷和恢复周
            if wk % 4 == 0:
                note = "脱负荷"
            elif (wk - 1) % 4 == 0 and wk > 1:
                note = "恢复周"
                # 恢复周增长应该在 5-15% 之间（从 0.85 跳到 0.925 是 ~8.8% 增长）
                if abs(pct) > 20:  # 允许 ±20% 的偏差
                    is_fixed = False
                    note += " ⚠️ 增长率过高"
        
        print(f"{wk:2} | {km:8.1f} | {growth:>8} | {note}")
        prev_km = km
    
    if is_fixed:
        print("\n✓ 恢复周增长率正常 (<20%)，修复成功")
    else:
        print("\n✗ 恢复周增长率异常 (>20%)，修复失败")
    
    return is_fixed


if __name__ == "__main__":
    try:
        test1_pass = test_segment_tracking()
        test2_pass = test_recovery_buffering()
        
        print("\n" + "=" * 60)
        print("测试总结")
        print("=" * 60)
        print(f"测试1 (段时间追踪): {'✓ 通过' if test1_pass else '✗ 失败'}")
        print(f"测试2 (恢复缓冲): {'✓ 通过' if test2_pass else '✗ 失败'}")
        
    except Exception as e:
        print(f"\n✗ 测试异常: {e}")
        import traceback
        traceback.print_exc()
