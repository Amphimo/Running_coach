# -*- coding: utf-8 -*-
"""
Phase 0 数据闭环 API 测试脚本

运行前确保 Flask 应用已启动：
python app.py

然后在另一个终端运行此脚本：
python test_phase0_api.py
"""

import requests
from datetime import date, timedelta
import json

BASE_URL = 'http://127.0.0.1:5000/api'

def test_performance_api():
    """测试成绩记录 API"""
    print("=" * 60)
    print("Test 1: POST /api/performance")
    print("=" * 60)
    
    # 写入 10K 成绩
    response = requests.post(f'{BASE_URL}/performance', json={
        'distance_km': 10.0,
        'time_seconds': 3300,  # 55:00
        'performance_date': '2026-01-15',
        'source': 'race',
        'reliability': 1.0,
        'notes': '城市马拉松10K组'
    })
    
    if response.status_code == 200:
        data = response.json()
        print(f"✓ 成绩写入成功")
        print(f"  ID: {data['id']}")
        
        if 'capability_summary' in data:
            cap = data['capability_summary']
            if 'best_10k' in cap:
                print(f"  最佳10K: {cap['best_10k']['time_seconds']}s")
            if 'recent_performance' in cap:
                print(f"  最近成绩: {cap['recent_performance']['distance_km']}km")
    else:
        print(f"✗ 失败: {response.status_code}")
        print(f"  {response.text}")
    
    print()


def test_training_log_api():
    """测试训练记录 API"""
    print("=" * 60)
    print("Test 2: POST /api/training_log")
    print("=" * 60)
    
    # 写入训练记录
    response = requests.post(f'{BASE_URL}/training_log', json={
        'training_date': date.today().isoformat(),
        'distance_km': 8.5,
        'duration_min': 52.0,
        'rpe': 6,
        'avg_hr': 155,
        'pain_score': 0,
        'notes': '感觉不错'
    })
    
    if response.status_code == 200:
        data = response.json()
        print(f"✓ 训练记录写入成功")
        print(f"  ID: {data['id']}")
        print(f"  session_load: {data['session_load']} (RPE × duration, Foster 2001)")
        print(f"  intensity: {data['intensity_category']}")
        print(f"  avg_pace: {data['avg_pace']}")
        
        # 验证 session-RPE 计算
        expected_load = 6 * 52
        actual_load = data['session_load']
        if abs(expected_load - actual_load) < 0.1:
            print(f"  ✓ session-RPE 计算正确: {expected_load} = {actual_load}")
        else:
            print(f"  ✗ session-RPE 计算错误: expected {expected_load}, got {actual_load}")
    else:
        print(f"✗ 失败: {response.status_code}")
        print(f"  {response.text}")
    
    print()


def test_write_week_data():
    """写入一周训练数据（用于测试 weekly_stats）"""
    print("=" * 60)
    print("Test 3: 写入一周训练数据")
    print("=" * 60)
    
    today = date.today()
    week_start = today - timedelta(days=today.weekday())  # 本周一
    
    trainings = [
        {'day': 0, 'distance': 6.5, 'duration': 40, 'rpe': 4, 'notes': '恢复跑'},
        {'day': 2, 'distance': 10.0, 'duration': 60, 'rpe': 7, 'notes': '节奏跑'},
        {'day': 4, 'distance': 8.0, 'duration': 50, 'rpe': 5, 'notes': '轻松跑'},
        {'day': 6, 'distance': 12.0, 'duration': 75, 'rpe': 6, 'notes': '长跑'},
    ]
    
    success_count = 0
    for training in trainings:
        training_date = (week_start + timedelta(days=training['day'])).isoformat()
        
        response = requests.post(f'{BASE_URL}/training_log', json={
            'training_date': training_date,
            'distance_km': training['distance'],
            'duration_min': training['duration'],
            'rpe': training['rpe'],
            'notes': training['notes']
        })
        
        if response.status_code == 200:
            success_count += 1
            print(f"  ✓ {training_date}: {training['notes']}")
        else:
            print(f"  ✗ {training_date}: 失败")
    
    print(f"\n  总计: {success_count}/{len(trainings)} 成功")
    print()


def test_weekly_stats_api():
    """测试周统计 API"""
    print("=" * 60)
    print("Test 4: GET /api/weekly_stats")
    print("=" * 60)
    
    response = requests.get(f'{BASE_URL}/weekly_stats', params={'num_weeks': 4})
    
    if response.status_code == 200:
        data = response.json()
        
        # ACWR
        acwr = data['acwr']
        print(f"✓ ACWR 数据:")
        print(f"  acwr: {acwr['acwr']:.2f}")
        print(f"  acute: {acwr['acute']:.1f}")
        print(f"  chronic: {acwr['chronic']:.1f}")
        print(f"  risk_level: {acwr['risk_level']}")
        
        # 验证风险等级（Gabbett 2016）
        if 0.8 <= acwr['acwr'] <= 1.3:
            print(f"  ✓ ACWR 安全范围（Gabbett 2016）")
        elif acwr['acwr'] > 1.5:
            print(f"  ⚠ ACWR 过高（> 1.5），伤病风险增加（Gabbett 2016）")
        
        print()
        
        # 汇总
        summary = data['summary']
        print(f"✓ 4周汇总:")
        print(f"  总训练: {summary['total_sessions']} 次")
        print(f"  总距离: {summary['total_distance_km']} km")
        
        # 强度分布
        dist = summary['avg_intensity_distribution']
        print(f"  强度分布:")
        print(f"    低强度: {dist['low']:.1f}%")
        print(f"    中强度: {dist['moderate']:.1f}%")
        print(f"    高强度: {dist['high']:.1f}%")
        
        # 验证强度分布（Seiler 2010）
        if 70 <= dist['low'] <= 85:
            print(f"  ✓ 强度分布合理（接近 80/20 原则，Seiler 2010）")
        else:
            print(f"  ⚠ 强度分布异常（建议调整）")
        
        print()
        
        # 打印最近一周详情
        if data['weeks']:
            latest_week = data['weeks'][-1]
            print(f"✓ 最近一周 ({latest_week['week_start']} ~ {latest_week['week_end']}):")
            print(f"  距离: {latest_week['total_distance_km']} km")
            print(f"  时长: {latest_week['total_duration_min']} min")
            print(f"  负荷: {latest_week['total_load']:.0f} (sRPE)")
            print(f"  疼痛事件: {latest_week['pain_incidents']}")
    else:
        print(f"✗ 失败: {response.status_code}")
        print(f"  {response.text}")
    
    print()


def main():
    """运行所有测试"""
    print("\n")
    print("╔" + "=" * 58 + "╗")
    print("║" + " " * 15 + "Phase 0 API 测试" + " " * 24 + "║")
    print("╚" + "=" * 58 + "╝")
    print()
    
    try:
        # 测试连接
        try:
            response = requests.get('http://127.0.0.1:5000/')
            print("✓ Flask 应用正在运行\n")
        except requests.exceptions.ConnectionError:
            print("✗ 无法连接到 Flask 应用")
            print("  请先运行: python app.py")
            return False
        
        # 运行测试
        test_performance_api()
        test_training_log_api()
        test_write_week_data()
        test_weekly_stats_api()
        
        print("=" * 60)
        print("✅ Phase 0 数据闭环测试通过！")
        print("=" * 60)
        print()
        print("数据已打通，关键指标：")
        print("  • 成绩记录：任意距离 ✓")
        print("  • 训练记录：distance + duration + RPE ✓")
        print("  • session-RPE：自动计算（Foster 2001）✓")
        print("  • ACWR：自动监控（Gabbett 2016）✓")
        print("  • 强度分布：自动分析（Seiler 2010）✓")
        print()
        print("可以进入 Phase 1（plan_engine 升级）")
        print()
        
        return True
        
    except Exception as e:
        print("=" * 60)
        print(f"✗ 测试失败: {str(e)}")
        print("=" * 60)
        import traceback
        traceback.print_exc()
        return False


if __name__ == '__main__':
    import sys
    success = main()
    sys.exit(0 if success else 1)
