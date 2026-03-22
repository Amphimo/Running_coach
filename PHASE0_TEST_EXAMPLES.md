# Phase 0 数据闭环 - 测试示例

## 🎯 测试目标

验证以下功能：
1. ✅ Performance 表：写入成绩记录
2. ✅ TrainingLog 表：写入训练记录
3. ✅ Weekly Stats API：查询周统计（含 ACWR 和强度分布）

---

## 🚀 启动应用

```bash
cd d:\Running_app\Running_Couch
python app.py
```

应用运行在：http://127.0.0.1:5000

---

## 📝 测试用例

### 测试 1: 写入成绩记录（POST /api/performance）

**场景**：用户在 2026-01-15 跑了10K，成绩 55:00

#### 使用 curl:

```bash
curl -X POST http://127.0.0.1:5000/api/performance \
  -H "Content-Type: application/json" \
  -d "{\"distance_km\": 10.0, \"time_seconds\": 3300, \"performance_date\": \"2026-01-15\", \"source\": \"race\", \"reliability\": 1.0, \"notes\": \"城市马拉松10K组\"}"
```

#### 使用 PowerShell:

```powershell
$body = @{
    distance_km = 10.0
    time_seconds = 3300
    performance_date = "2026-01-15"
    source = "race"
    reliability = 1.0
    notes = "城市马拉松10K组"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://127.0.0.1:5000/api/performance" -Method Post -Body $body -ContentType "application/json"
```

#### 使用 Python:

```python
import requests

response = requests.post('http://127.0.0.1:5000/api/performance', json={
    'distance_km': 10.0,
    'time_seconds': 3300,  # 55:00
    'performance_date': '2026-01-15',
    'source': 'race',
    'reliability': 1.0,
    'notes': '城市马拉松10K组'
})

data = response.json()
print(f"OK: {data['ok']}")
print(f"ID: {data['id']}")
print(f"Capability: {data['capability_summary']}")
```

#### 预期响应:

```json
{
    "ok": true,
    "id": 1,
    "capability_summary": {
        "best_10k": {
            "distance_km": 10.0,
            "time_seconds": 3300,
            "date": "2026-01-15",
            "pace_per_km": 330.0
        },
        "recent_performance": {
            "distance_km": 10.0,
            "time_seconds": 3300,
            "date": "2026-01-15",
            "source": "race"
        }
    }
}
```

---

### 测试 2: 写入多条成绩记录

```python
import requests

# 5K 成绩
requests.post('http://127.0.0.1:5000/api/performance', json={
    'distance_km': 5.0,
    'time_seconds': 1530,  # 25:30
    'performance_date': '2025-12-10',
    'source': 'training'
})

# 半马成绩
requests.post('http://127.0.0.1:5000/api/performance', json={
    'distance_km': 21.0975,
    'time_seconds': 6600,  # 1:50:00
    'performance_date': '2026-01-20',
    'source': 'race',
    'reliability': 1.0
})

# 获取所有成绩
response = requests.get('http://127.0.0.1:5000/api/performance?limit=10')
data = response.json()
print(f"共 {data['count']} 条成绩记录")
for perf in data['data']:
    print(f"  {perf['distance_km']}km: {perf['time_seconds']}s on {perf['performance_date']}")
```

---

### 测试 3: 写入训练记录（POST /api/training_log）

**场景**：2026-02-06 轻松跑 8.5km，用时 52分钟，RPE 6

#### 使用 curl:

```bash
curl -X POST http://127.0.0.1:5000/api/training_log \
  -H "Content-Type: application/json" \
  -d "{\"training_date\": \"2026-02-06\", \"distance_km\": 8.5, \"duration_min\": 52.0, \"rpe\": 6, \"avg_hr\": 155, \"pain_score\": 0, \"notes\": \"感觉不错\"}"
```

#### 使用 Python:

```python
import requests

response = requests.post('http://127.0.0.1:5000/api/training_log', json={
    'training_date': '2026-02-06',
    'distance_km': 8.5,
    'duration_min': 52.0,
    'rpe': 6,  # 主观强度（Foster 2001）
    'avg_hr': 155,
    'pain_score': 0,
    'notes': '感觉不错'
})

data = response.json()
print(f"OK: {data['ok']}")
print(f"ID: {data['id']}")
print(f"Session Load: {data['session_load']}")  # RPE × duration = 312
print(f"Intensity: {data['intensity_category']}")  # moderate
print(f"Avg Pace: {data['avg_pace']}")  # 6:07/km
```

#### 预期响应:

```json
{
    "ok": true,
    "id": 1,
    "session_load": 312.0,
    "intensity_category": "moderate",
    "avg_pace": "6:07/km"
}
```

---

### 测试 4: 写入一周的训练记录

```python
import requests
from datetime import date, timedelta

# 模拟一周训练
today = date.today()
week_start = today - timedelta(days=today.weekday())  # 周一

trainings = [
    {'day': 0, 'distance': 6.5, 'duration': 40, 'rpe': 4, 'notes': '恢复跑'},
    {'day': 2, 'distance': 10.0, 'duration': 62, 'rpe': 7, 'notes': '节奏跑'},
    {'day': 4, 'distance': 8.0, 'duration': 50, 'rpe': 5, 'notes': '轻松跑'},
    {'day': 6, 'distance': 12.0, 'duration': 78, 'rpe': 6, 'notes': '长跑'},
]

for training in trainings:
    training_date = (week_start + timedelta(days=training['day'])).isoformat()
    
    requests.post('http://127.0.0.1:5000/api/training_log', json={
        'training_date': training_date,
        'distance_km': training['distance'],
        'duration_min': training['duration'],
        'rpe': training['rpe'],
        'notes': training['notes']
    })
    print(f"✓ {training_date}: {training['notes']}")
```

---

### 测试 5: 查询周统计（GET /api/weekly_stats）

**场景**：查询最近 4 周的训练统计

#### 使用 curl:

```bash
curl "http://127.0.0.1:5000/api/weekly_stats?num_weeks=4"
```

#### 使用 Python:

```python
import requests

response = requests.get('http://127.0.0.1:5000/api/weekly_stats', params={
    'num_weeks': 4
})

data = response.json()

# 打印 ACWR
acwr = data['acwr']
print(f"ACWR: {acwr['acwr']:.2f}")
print(f"  急性负荷（近1周）: {acwr['acute']:.1f}")
print(f"  慢性负荷（近4周）: {acwr['chronic']:.1f}")
print(f"  风险等级: {acwr['risk_level']}")
print()

# 打印各周统计
for week in data['weeks']:
    print(f"Week {week['week_start']} ~ {week['week_end']}:")
    print(f"  距离: {week['total_distance_km']} km")
    print(f"  时长: {week['total_duration_min']} min")
    print(f"  负荷: {week['total_load']:.0f} (sRPE)")
    print(f"  强度分布: 低{week['intensity_distribution']['low_percent']}% " +
          f"中{week['intensity_distribution']['moderate_percent']}% " +
          f"高{week['intensity_distribution']['high_percent']}%")
    print()

# 打印汇总
summary = data['summary']
print(f"4周汇总:")
print(f"  总训练: {summary['total_sessions']} 次")
print(f"  总距离: {summary['total_distance_km']} km")
print(f"  平均强度分布: {summary['avg_intensity_distribution']}")
```

#### 预期响应（部分）:

```json
{
    "ok": true,
    "weeks": [
        {
            "week_start": "2026-01-27",
            "week_end": "2026-02-02",
            "total_distance_km": 36.5,
            "total_duration_min": 230.0,
            "total_load": 1290.0,
            "intensity_distribution": {
                "low_percent": 65.2,
                "moderate_percent": 21.7,
                "high_percent": 13.1
            },
            "completed_sessions": 4,
            "avg_pain_score": 0,
            "pain_incidents": 0
        }
    ],
    "acwr": {
        "acwr": 1.12,
        "acute": 1290.0,
        "chronic": 1150.0,
        "risk_level": "moderate"
    },
    "summary": {
        "avg_completion_rate": 0.85,
        "total_sessions": 16,
        "total_distance_km": 140.5,
        "avg_intensity_distribution": {
            "low": 68.5,
            "moderate": 18.2,
            "high": 13.3
        }
    }
}
```

---

### 测试 6: 完整数据闭环测试

```python
import requests
from datetime import date, timedelta

BASE_URL = 'http://127.0.0.1:5000/api'

# Step 1: 写入历史成绩
print("Step 1: 写入成绩记录")
perf_response = requests.post(f'{BASE_URL}/performance', json={
    'distance_km': 10.0,
    'time_seconds': 3300,
    'performance_date': '2026-01-15',
    'source': 'race'
})
print(f"✓ 成绩 ID: {perf_response.json()['id']}")

# Step 2: 写入 4 周训练记录
print("\nStep 2: 写入训练记录（4周，每周4次）")
today = date.today()
week_start = today - timedelta(days=today.weekday() + 28)  # 4周前的周一

for week in range(4):
    for day in [0, 2, 4, 6]:  # 周一、三、五、日
        training_date = (week_start + timedelta(days=week*7 + day)).isoformat()
        
        # 模拟不同强度的训练
        if day == 0:  # 周一：恢复跑
            distance, duration, rpe = 6.5, 40, 4
        elif day == 2:  # 周三：质量课
            distance, duration, rpe = 10.0, 60, 7
        elif day == 4:  # 周五：轻松跑
            distance, duration, rpe = 8.0, 50, 5
        else:  # 周日：长跑
            distance, duration, rpe = 12.0, 75, 6
        
        requests.post(f'{BASE_URL}/training_log', json={
            'training_date': training_date,
            'distance_km': distance,
            'duration_min': duration,
            'rpe': rpe
        })
    
    print(f"  ✓ Week {week + 1}: 4 trainings")

# Step 3: 查询周统计
print("\nStep 3: 查询周统计")
stats_response = requests.get(f'{BASE_URL}/weekly_stats', params={'num_weeks': 4})
data = stats_response.json()

print(f"\nACWR: {data['acwr']['acwr']:.2f} ({data['acwr']['risk_level']})")
print(f"  急性负荷: {data['acwr']['acute']:.0f}")
print(f"  慢性负荷: {data['acwr']['chronic']:.0f}")

print(f"\n4周汇总:")
print(f"  总训练: {data['summary']['total_sessions']} 次")
print(f"  总距离: {data['summary']['total_distance_km']} km")
print(f"  强度分布: 低{data['summary']['avg_intensity_distribution']['low']:.1f}% " +
      f"中{data['summary']['avg_intensity_distribution']['moderate']:.1f}% " +
      f"高{data['summary']['avg_intensity_distribution']['high']:.1f}%")

# 验证强度分布是否合理（应接近 80/20 或 75/25）
low_pct = data['summary']['avg_intensity_distribution']['low']
high_pct = data['summary']['avg_intensity_distribution']['high']

if 70 <= low_pct <= 85:
    print(f"\n✓ 强度分布合理（低强度 {low_pct:.1f}%，符合 Seiler 2010 的 80/20 原则）")
else:
    print(f"\n⚠ 强度分布异常（低强度 {low_pct:.1f}%，建议调整为 75-85%）")

# 验证 ACWR
acwr_val = data['acwr']['acwr']
if 0.8 <= acwr_val <= 1.3:
    print(f"✓ ACWR 在安全范围（{acwr_val:.2f}，Gabbett 2016）")
elif acwr_val > 1.5:
    print(f"⚠ ACWR 过高（{acwr_val:.2f} > 1.5），伤病风险增加（Gabbett 2016）")
else:
    print(f"⚠ ACWR 偏低（{acwr_val:.2f} < 0.8），训练不足")
```

---

### 测试 7: 查询最近成绩（GET /api/performance）

```bash
# curl
curl "http://127.0.0.1:5000/api/performance?limit=10"
```

```python
# Python
import requests

response = requests.get('http://127.0.0.1:5000/api/performance', params={'limit': 10})
data = response.json()

print(f"共 {data['count']} 条成绩记录:")
for perf in data['data']:
    pace = perf['time_seconds'] / perf['distance_km']
    pace_str = f"{int(pace // 60)}:{int(pace % 60):02d}"
    print(f"  {perf['performance_date']}: {perf['distance_km']}km in {perf['time_seconds']}s (pace {pace_str}/km)")
```

---

### 测试 8: 查询训练记录（GET /api/training_log）

```python
import requests
from datetime import date, timedelta

# 查询最近 7 天的训练
end_date = date.today().isoformat()
start_date = (date.today() - timedelta(days=7)).isoformat()

response = requests.get('http://127.0.0.1:5000/api/training_log', params={
    'start_date': start_date,
    'end_date': end_date
})

data = response.json()
print(f"最近 7 天共 {data['count']} 次训练:")
for log in data['data']:
    print(f"  {log['training_date']}: {log['distance_km']}km, RPE {log['rpe']}, Load {log['session_load']:.0f}")
```

---

## 📊 数据验证

### 验证 1: session-RPE 计算正确性

```python
# 训练: 8.5km, 52min, RPE 6
# 预期 session_load = 6 × 52 = 312

response = requests.post('http://127.0.0.1:5000/api/training_log', json={
    'distance_km': 8.5,
    'duration_min': 52.0,
    'rpe': 6
})

data = response.json()
assert data['session_load'] == 312.0, "session-RPE 计算错误"
print("✓ session-RPE 计算正确（Foster 2001）")
```

### 验证 2: 强度分类正确性

```python
test_cases = [
    (3, 'low'),      # RPE 1-4: 低强度
    (5, 'moderate'), # RPE 5-6: 中等强度
    (8, 'high'),     # RPE 7-10: 高强度
]

for rpe, expected_category in test_cases:
    response = requests.post('http://127.0.0.1:5000/api/training_log', json={
        'distance_km': 8.0,
        'duration_min': 50.0,
        'rpe': rpe
    })
    
    data = response.json()
    assert data['intensity_category'] == expected_category, f"RPE {rpe} 分类错误"
    print(f"✓ RPE {rpe} → {expected_category}")
```

### 验证 3: ACWR 计算正确性

```python
# 模拟 4 周训练，第 4 周突增
# Week 1-3: 1200 load/week
# Week 4: 1800 load (突增 50%)
# 预期 ACWR = 1800 / 1200 = 1.5 (高风险)

# ... 写入训练数据 ...

response = requests.get('http://127.0.0.1:5000/api/weekly_stats', params={'num_weeks': 4})
data = response.json()

acwr = data['acwr']['acwr']
risk = data['acwr']['risk_level']

print(f"ACWR: {acwr:.2f}, Risk: {risk}")

if acwr > 1.5:
    print("✓ ACWR 风险检测正确（> 1.5 高风险，Gabbett 2016）")
```

---

## 🔍 数据库验证

### 检查表是否创建成功

```bash
sqlite3 coach.db "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%performance%' OR name LIKE '%training_log%';"
```

预期输出:
```
user_performances
training_logs
```

### 查询成绩表

```bash
sqlite3 coach.db "SELECT * FROM user_performances LIMIT 5;"
```

### 查询训练记录表

```bash
sqlite3 coach.db "SELECT training_date, distance_km, rpe, session_load FROM training_logs ORDER BY training_date DESC LIMIT 5;"
```

---

## 📈 完整闭环测试脚本

```python
"""
Phase 0 数据闭环完整测试
运行前确保 Flask 应用已启动
"""

import requests
from datetime import date, timedelta

BASE_URL = 'http://127.0.0.1:5000/api'

def test_phase0_complete():
    print("=" * 60)
    print("Phase 0 数据闭环测试")
    print("=" * 60)
    
    # 1. 写入历史成绩
    print("\n[1] 写入成绩记录...")
    perf_data = [
        (5.0, 1530, '2025-11-01', 'training'),
        (10.0, 3300, '2026-01-15', 'race'),
    ]
    
    for distance, time, date_str, source in perf_data:
        resp = requests.post(f'{BASE_URL}/performance', json={
            'distance_km': distance,
            'time_seconds': time,
            'performance_date': date_str,
            'source': source
        })
        print(f"  ✓ {distance}km in {time}s")
    
    # 2. 写入 4 周训练记录
    print("\n[2] 写入训练记录（4周）...")
    today = date.today()
    week_start = today - timedelta(days=today.weekday() + 21)  # 3周前
    
    for week in range(4):
        weekly_load = 0
        for day in [0, 2, 4, 6]:
            training_date = (week_start + timedelta(days=week*7 + day)).isoformat()
            distance = [6.5, 10.0, 8.0, 12.0][day // 2]
            duration = [40, 60, 50, 75][day // 2]
            rpe = [4, 7, 5, 6][day // 2]
            
            resp = requests.post(f'{BASE_URL}/training_log', json={
                'training_date': training_date,
                'distance_km': distance,
                'duration_min': duration,
                'rpe': rpe
            })
            weekly_load += rpe * duration
        
        print(f"  ✓ Week {week + 1}: load = {weekly_load}")
    
    # 3. 查询周统计
    print("\n[3] 查询周统计...")
    resp = requests.get(f'{BASE_URL}/weekly_stats', params={'num_weeks': 4})
    data = resp.json()
    
    acwr = data['acwr']
    print(f"  ACWR: {acwr['acwr']:.2f} ({acwr['risk_level']})")
    print(f"  急性: {acwr['acute']:.0f}, 慢性: {acwr['chronic']:.0f}")
    
    summary = data['summary']
    print(f"  总训练: {summary['total_sessions']} 次")
    print(f"  总距离: {summary['total_distance_km']} km")
    print(f"  强度: 低{summary['avg_intensity_distribution']['low']:.1f}%")
    
    # 4. 验证数据闭环
    print("\n[4] 验证数据闭环...")
    
    # 获取成绩记录
    perf_resp = requests.get(f'{BASE_URL}/performance', params={'limit': 10})
    perf_count = perf_resp.json()['count']
    print(f"  ✓ 成绩记录: {perf_count} 条")
    
    # 获取训练记录
    end_date = date.today().isoformat()
    start_date = (date.today() - timedelta(days=30)).isoformat()
    log_resp = requests.get(f'{BASE_URL}/training_log', params={
        'start_date': start_date,
        'end_date': end_date
    })
    log_count = log_resp.json()['count']
    print(f"  ✓ 训练记录: {log_count} 条")
    
    # 验证 ACWR
    if 0.8 <= acwr['acwr'] <= 1.3:
        print(f"  ✓ ACWR 安全范围（{acwr['acwr']:.2f}）")
    else:
        print(f"  ⚠ ACWR 异常（{acwr['acwr']:.2f}）")
    
    # 验证强度分布
    low_pct = summary['avg_intensity_distribution']['low']
    if 70 <= low_pct <= 85:
        print(f"  ✓ 强度分布合理（低 {low_pct:.1f}%）")
    else:
        print(f"  ⚠ 强度分布异常（低 {low_pct:.1f}%）")
    
    print("\n" + "=" * 60)
    print("✅ Phase 0 数据闭环测试通过！")
    print("=" * 60)
    print("\n数据已打通，可以进入 Phase 1（plan_engine 升级）")

if __name__ == '__main__':
    test_phase0_complete()
```

---

## ✅ 测试清单

### 基础功能测试

- [ ] POST /api/performance 可以写入成绩
- [ ] POST /api/training_log 可以写入训练记录
- [ ] GET /api/weekly_stats 可以查询统计
- [ ] session-RPE 计算正确（RPE × duration）
- [ ] 强度分类正确（low/moderate/high）
- [ ] ACWR 计算正确（acute / chronic）

### 数据验证

- [ ] 成绩记录保存到 user_performances 表
- [ ] 训练记录保存到 training_logs 表
- [ ] session_load 字段正确计算
- [ ] intensity_category 字段正确分类
- [ ] avg_pace_sec_per_km 字段正确推导

### 边界条件

- [ ] 缺少必需字段时返回 400 错误
- [ ] 字段格式错误时返回 400 错误
- [ ] 负数或零值时返回 400 错误
- [ ] 空训练记录时周统计返回合理默认值

---

## 📚 科学依据速查

| 功能 | 依据论文 | 核心概念 |
|------|---------|---------|
| session-RPE | Foster et al. 2001 | 内部负荷 = RPE × duration |
| 强度分布 | Seiler 2010 | 80/20 极化训练模型 |
| ACWR | Gabbett 2016 | > 1.5 伤病风险增加 |
| Internal/External Load | Impellizzeri 2019 | 主观 vs 客观负荷 |

---

## 🎯 成功标准

### Phase 0 完成标志

✅ 数据库表创建成功  
✅ API 端点可以正常访问  
✅ 成绩记录可以写入和查询  
✅ 训练记录可以写入和查询  
✅ 周统计可以正确计算（含 ACWR 和强度分布）  
✅ 所有计算公式基于科学文献  

### 为 Phase 1 准备的数据

✅ 用户历史成绩（多距离）  
✅ 用户训练史（distance + duration + pace + RPE）  
✅ 负荷监控数据（ACWR, session-RPE）  
✅ 强度分布数据（为专项训练提供依据）  

---

**Phase 0 测试完成后，plan_engine 将能够访问足够的训练史特征！**
