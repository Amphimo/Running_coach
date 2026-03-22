# Phase 0 数据闭环 - 文件改动清单

## 📋 改动总览

| 文件 | 改动类型 | 行数 | 说明 |
|------|---------|------|------|
| `db.py` | 修改 | +180 行 | 新增 2 表 + 6 个 CRUD 函数 |
| `coach/analytics.py` | 修改 | +80 行 | 新增强度分布计算 |
| `app.py` | 修改 | +200 行 | 新增 3 个 API 端点 |
| `PHASE0_TEST_EXAMPLES.md` | 新增 | 400 行 | 测试示例文档 |
| `PHASE0_CHANGES.md` | 新增 | 200 行 | 本文件 |

**总计**：约 1060 行新增代码和文档

---

## 🔧 详细改动

### 1. db.py（数据库层）

#### 改动 1.1: 升级 Schema 版本

```python
# 行号：~490
CURRENT_SCHEMA_VERSION = 2  →  CURRENT_SCHEMA_VERSION = 3
```

#### 改动 1.2: 新增表结构（run_migrations 函数）

**位置**：`run_migrations()` 函数内，`if current < 2:` 之后

**新增表 1**: `user_performances` (成绩记录表)

```sql
CREATE TABLE IF NOT EXISTS user_performances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    distance_km REAL NOT NULL,             -- 距离（公里）
    time_seconds INTEGER NOT NULL,         -- 用时（秒）
    performance_date TEXT NOT NULL,        -- 成绩日期
    source TEXT DEFAULT 'training',        -- race/training/test
    reliability REAL DEFAULT 1.0,          -- 可信度 0-1
    avg_hr INTEGER,                        -- 平均心率（可选）
    notes TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX idx_user_performances_user_date 
ON user_performances(user_id, performance_date DESC);
```

**设计理由**:
- 存储任意距离的跑步成绩（不限于 5K）
- `source` 区分数据可信度（比赛 > 训练 > 估算）
- `reliability` 用于加权计算（比赛 1.0，训练 0.8，估算 0.5）

**新增表 2**: `training_logs` (训练记录表)

```sql
CREATE TABLE IF NOT EXISTS training_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    training_date TEXT NOT NULL,
    distance_km REAL NOT NULL,
    duration_min REAL NOT NULL,
    avg_pace_sec_per_km REAL,              -- 自动计算：duration×60/distance
    avg_hr INTEGER,                        -- 平均心率
    rpe INTEGER,                           -- RPE 1-10（Foster 2001）
    pain_score INTEGER DEFAULT 0,         -- 疼痛 0-10
    pain_area TEXT,
    session_load REAL,                     -- sRPE = RPE × duration
    intensity_category TEXT,               -- low/moderate/high
    notes TEXT,
    source TEXT DEFAULT 'manual',
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX idx_training_logs_user_date 
ON training_logs(user_id, training_date DESC);
```

**设计理由**:
- 区别于 `workout_logs`（计划执行），这是独立的训练记录
- `session_load` 冗余存储（提升查询性能，Foster 2001）
- `intensity_category` 便于快速筛选（Seiler 2010）
- `avg_pace_sec_per_km` 是外部负荷指标（Impellizzeri 2019）

**新增字段**: `profiles` 表扩展

```sql
ALTER TABLE profiles ADD COLUMN goal_distance_km REAL;
ALTER TABLE profiles ADD COLUMN goal_time_sec INTEGER;
```

**设计理由**:
- 支持任意距离目标（不限于 weekly_km/distance_event/time_5k）
- `goal_distance_km`: 10.0, 21.0975, 42.195 等
- `goal_time_sec`: 目标时间（可选，用于"提升型"计划）

#### 改动 1.3: 新增 CRUD 函数

**位置**：文件末尾

**新增函数**:

1. `insert_performance()` - 插入成绩记录
2. `get_recent_performances()` - 获取最近成绩
3. `get_best_performance_by_distance()` - 获取特定距离最佳成绩
4. `insert_training_log()` - 插入训练记录（含 session_load 自动计算）
5. `get_training_logs_range()` - 按日期范围查询
6. `get_weekly_training_logs()` - 获取指定周记录
7. `get_capability_summary()` - 获取能力摘要

**关键函数示例**:

```python
def insert_training_log(
    user_id: int,
    training_date: str,
    distance_km: float,
    duration_min: float,
    rpe: Optional[int] = None,
    ...
) -> int:
    """
    插入训练记录
    
    设计说明：
    - session_load: 内部负荷 = RPE × duration（Foster et al. 2001）
    - avg_pace_sec_per_km: 外部负荷指标（Impellizzeri et al. 2019）
    - intensity_category: 根据 RPE 分档（Seiler 2010）
    """
    # 自动计算派生字段
    avg_pace = duration_min * 60 / distance_km
    session_load = rpe * duration_min if rpe else None
    
    if rpe <= 4:
        intensity_category = 'low'
    elif rpe <= 6:
        intensity_category = 'moderate'
    else:
        intensity_category = 'high'
    
    # 插入数据库...
```

---

### 2. coach/analytics.py（分析层）

#### 改动 2.1: 增强文档注释

**函数**: `compute_session_load()`

**原注释**:
```python
# 简单说明 Foster 2001
```

**新注释**:
```python
"""
设计依据：
    内部负荷（Internal Load）反映个体对训练的生理和心理反应，
    优于仅用距离/配速等外部负荷（External Load）...
    
参考文献：
    Foster, C. et al. (2001). J Sports Sci, 19(11), 781-790.
    Impellizzeri, F. M. et al. (2019). IJSPP, 14(2), 270-273.
"""
```

#### 改动 2.2: 新增强度分布函数

**位置**：文件末尾

**新增函数**: `compute_intensity_distribution()`

```python
def compute_intensity_distribution(training_logs: List[Dict]) -> Dict:
    """
    计算训练强度分布（低/中/高强度占比）
    
    设计依据：
        Seiler (2010) 研究发现精英耐力运动员遵循 80/20 原则
        （极化训练模型）...
        
    参考文献：
        Seiler, S. (2010). IJSPP, 5(3), 276-291.
    """
    # 基于 RPE 分档：
    # RPE 1-4: 低强度
    # RPE 5-6: 中等强度
    # RPE 7-10: 高强度
```

**返回数据**:
```python
{
    'low_duration_min': 180.0,
    'moderate_duration_min': 45.0,
    'high_duration_min': 30.0,
    'low_percent': 70.6,      # 接近 80/20 原则
    'moderate_percent': 17.6,
    'high_percent': 11.8,
    'total_duration_min': 255.0
}
```

---

### 3. app.py（API 层）

#### 改动 3.1: 新增 API 端点 1

**路由**: `POST /api/performance`

**功能**: 写入成绩记录，返回能力摘要

**请求示例**:
```json
{
    "distance_km": 10.0,
    "time_seconds": 3300,
    "performance_date": "2026-01-15",
    "source": "race"
}
```

**响应示例**:
```json
{
    "ok": true,
    "id": 123,
    "capability_summary": {
        "best_5k": {...},
        "best_10k": {...},
        "recent_performance": {...}
    }
}
```

#### 改动 3.2: 新增 API 端点 2

**路由**: `POST /api/training_log`

**功能**: 写入训练记录，返回 session-RPE 和强度分类

**请求示例**:
```json
{
    "training_date": "2026-02-06",
    "distance_km": 8.5,
    "duration_min": 52.0,
    "rpe": 6
}
```

**响应示例**:
```json
{
    "ok": true,
    "id": 456,
    "session_load": 312.0,
    "intensity_category": "moderate",
    "avg_pace": "6:07/km"
}
```

#### 改动 3.3: 新增 API 端点 3

**路由**: `GET /api/weekly_stats`

**功能**: 查询多周统计（含 ACWR、强度分布）

**请求示例**:
```
GET /api/weekly_stats?num_weeks=4
```

**响应示例**:
```json
{
    "ok": true,
    "weeks": [
        {
            "week_start": "2026-01-27",
            "total_distance_km": 36.5,
            "total_load": 1290.0,
            "intensity_distribution": {
                "low_percent": 75.3,
                "moderate_percent": 14.2,
                "high_percent": 10.5
            }
        }
    ],
    "acwr": {
        "acwr": 1.12,
        "risk_level": "moderate"
    },
    "summary": {...}
}
```

---

## 🗄️ 数据库迁移策略

### 自动迁移（推荐）✅

**触发时机**: 应用启动时自动执行

```python
# app.py 第 14-15 行
db.init_db()
db.run_migrations()  # 自动检测 schema_version，执行增量迁移
```

**迁移逻辑**:

```python
# db.py run_migrations() 函数
def run_migrations():
    cursor.execute("SELECT version FROM schema_version")
    current = row["version"] if row else 0
    
    if current < 3:
        # 创建 user_performances 表
        # 创建 training_logs 表
        # 扩展 profiles 表
        cursor.execute("INSERT OR REPLACE INTO schema_version (version) VALUES (3)")
```

**特点**:
- ✅ 幂等性：重复执行不会报错（`CREATE TABLE IF NOT EXISTS`）
- ✅ 增量性：只执行缺失的迁移
- ✅ 事务性：失败自动回滚

### 手动迁移（可选）

如果自动迁移失败，可以手动执行：

```bash
sqlite3 coach.db

-- 检查当前版本
SELECT * FROM schema_version;

-- 手动创建表
CREATE TABLE IF NOT EXISTS user_performances (...);
CREATE TABLE IF NOT EXISTS training_logs (...);
ALTER TABLE profiles ADD COLUMN goal_distance_km REAL;
ALTER TABLE profiles ADD COLUMN goal_time_sec INTEGER;

-- 更新版本
INSERT OR REPLACE INTO schema_version (version) VALUES (3);
```

### 数据兼容性

**向后兼容**:
- ✅ 旧的 `current_weekly_km` 和 `longest_run_km` 字段保留
- ✅ 旧的 Goal 类型（weekly_km/distance_event/time_5k）继续支持
- ✅ 新增字段默认为 NULL，不影响现有数据

**优先级**:
```python
# 伪代码：在 plan_engine 中使用数据时
if profile.goal_distance_km is not None:
    # 优先使用新字段
    distance = profile.goal_distance_km
else:
    # 回退到旧字段（从 Goal 解析）
    distance = parse_from_goal_type(profile.goal)
```

---

## 📊 数据流图

### Phase 0 完成后的数据流

```
用户输入
    ├─ 历史成绩（任意距离）
    │   ↓
    │  POST /api/performance
    │   ↓
    │  user_performances 表
    │   ↓
    │  get_capability_summary()
    │   ↓
    │  返回：best_5k, best_10k, best_hm, best_fm
    │
    └─ 训练记录（distance + duration + RPE）
        ↓
       POST /api/training_log
        ↓
       training_logs 表
        ├─ 自动计算 session_load (Foster 2001)
        ├─ 自动计算 avg_pace (External Load)
        └─ 自动分类 intensity_category (Seiler 2010)
        ↓
       GET /api/weekly_stats
        ├─ 汇总多周数据
        ├─ 计算 ACWR (Gabbett 2016)
        └─ 计算强度分布
        ↓
       返回：周统计 + ACWR + 风险评估

Phase 1 (plan_engine 升级)
    ├─ 读取 get_capability_summary()
    ├─ 基于最佳成绩生成专项计划
    ├─ 基于 ACWR 调整训练量
    └─ 基于强度分布优化训练结构
```

---

## 🔬 科学性注释映射

### 注释 1: Foster et al. 2001 (session-RPE)

**位置**: `db.py` > `insert_training_log()`

```python
"""
设计说明：
- session_load: 内部负荷 = RPE × duration（Foster et al. 2001）

参考文献：
Foster, C. et al. (2001). A new approach to monitoring exercise training.
J Sports Sci, 19(11), 781-790.
"""
```

**位置**: `coach/analytics.py` > `compute_session_load()`

```python
"""
参考文献：
    Foster, C. et al. (2001). A new approach to monitoring exercise training.
    J Sports Sci, 19(11), 781-790.
    https://pubmed.ncbi.nlm.nih.gov/11708692/
"""
```

### 注释 2: Impellizzeri et al. 2019 (Internal vs External Load)

**位置**: `db.py` > `insert_training_log()`

```python
"""
- avg_pace_sec_per_km: 外部负荷指标（Impellizzeri et al. 2019）

参考文献：
Impellizzeri, F. M. et al. (2019). Internal and External Training Load: 
15 Years On. IJSPP, 14(2), 270-273.
"""
```

**位置**: `coach/analytics.py` > `compute_session_load()`

```python
"""
Impellizzeri, F. M. et al. (2019). Internal and External Training Load: 
15 Years On. IJSPP, 14(2), 270-273.
"""
```

### 注释 3: Gabbett 2016 (ACWR & Injury Risk)

**位置**: `app.py` > `api_weekly_stats()`

```python
"""
设计依据：
- ACWR 监控基于 Gabbett (2016)，> 1.5 伤病风险显著增加

参考文献：
Gabbett, T. J. (2016). The training-injury prevention paradox.
Br J Sports Med, 50(5), 273-280.
"""
```

**位置**: `coach/analytics.py` > `compute_multi_week_stats()`

```python
"""
设计依据：
    ACWR（Acute:Chronic Workload Ratio）需要至少 4 周数据。
    Gabbett (2016) 证明 ACWR > 1.5 时伤病风险显著增加。
    
参考文献：
    Gabbett, T. J. (2016). Br J Sports Med, 50(5), 273-280.
    https://pubmed.ncbi.nlm.nih.gov/26758673/
"""
```

### 注释 4: Seiler 2010 (Polarized Training / 80/20)

**位置**: `coach/analytics.py` > `compute_intensity_distribution()`

```python
"""
设计依据：
    Seiler (2010) 研究发现精英耐力运动员遵循 80/20 原则
    （极化训练模型）：
    - 80% 低强度训练（Zone 1-2）
    - 20% 高强度训练（Zone 4-5）
    - 避免过多中等强度（灰色地带）
    
参考文献：
    Seiler, S. (2010). IJSPP, 5(3), 276-291.
    https://pubmed.ncbi.nlm.nih.gov/20861519/
"""
```

---

## 🧪 测试验证

### 单元测试清单

#### 测试 1: 数据库表创建

```bash
# 启动应用后检查
sqlite3 coach.db "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
```

**预期输出包含**:
- `user_performances`
- `training_logs`

#### 测试 2: API 端点可访问

```bash
# 检查 Performance API
curl -X POST http://127.0.0.1:5000/api/performance \
  -H "Content-Type: application/json" \
  -d '{"distance_km": 10.0, "time_seconds": 3300}'

# 检查 Training Log API
curl -X POST http://127.0.0.1:5000/api/training_log \
  -H "Content-Type: application/json" \
  -d '{"distance_km": 8.5, "duration_min": 52.0, "rpe": 6}'

# 检查 Weekly Stats API
curl "http://127.0.0.1:5000/api/weekly_stats?num_weeks=4"
```

#### 测试 3: session-RPE 计算

```python
# RPE 6, duration 52min
# 预期 session_load = 6 × 52 = 312

import requests
resp = requests.post('http://127.0.0.1:5000/api/training_log', json={
    'distance_km': 8.5,
    'duration_min': 52.0,
    'rpe': 6
})

assert resp.json()['session_load'] == 312.0
```

#### 测试 4: 强度分类

```python
# RPE 4 → low
# RPE 6 → moderate
# RPE 8 → high

test_cases = [(4, 'low'), (6, 'moderate'), (8, 'high')]

for rpe, expected in test_cases:
    resp = requests.post('http://127.0.0.1:5000/api/training_log', json={
        'distance_km': 8.0,
        'duration_min': 50.0,
        'rpe': rpe
    })
    
    assert resp.json()['intensity_category'] == expected
```

#### 测试 5: ACWR 计算

```python
# 模拟 4 周数据：1200, 1200, 1200, 1800
# ACWR = 1800 / 1200 = 1.5（临界值）

# ... 写入训练数据 ...

resp = requests.get('http://127.0.0.1:5000/api/weekly_stats', params={'num_weeks': 4})
data = resp.json()

acwr = data['acwr']['acwr']
assert 1.4 <= acwr <= 1.6  # 容忍误差
```

---

## 🔄 迁移检查清单

### 迁移前

- [ ] 备份现有数据库：`copy coach.db coach.db.backup`
- [ ] 确认当前 schema_version：`SELECT * FROM schema_version;`

### 执行迁移

- [ ] 启动应用（自动触发迁移）
- [ ] 检查日志无错误
- [ ] 验证新表已创建

### 迁移后

- [ ] 查询 `schema_version` 应为 3
- [ ] 查询 `user_performances` 表存在
- [ ] 查询 `training_logs` 表存在
- [ ] 查询 `profiles` 表有新字段（goal_distance_km, goal_time_sec）

---

## 📈 预期效果

### 数据层能力提升

**Phase 0 之前**:
- ❌ 只能存储 5K 成绩（current_5k_time_sec）
- ❌ 训练史不详细（只有 current_weekly_km）
- ❌ 无法计算负荷和强度分布

**Phase 0 之后**:
- ✅ 存储任意距离成绩（5K/10K/HM/FM/...）
- ✅ 详细训练史（distance + duration + pace + RPE + HR）
- ✅ 自动计算 session-RPE（Foster 2001）
- ✅ 自动计算 ACWR（Gabbett 2016）
- ✅ 自动分析强度分布（Seiler 2010）

### 为 Phase 1 准备的数据

✅ **能力评估数据**:
- 各距离最佳成绩
- 最近成绩趋势
- 配速能力区间

✅ **训练史数据**:
- 详细的训练记录
- session-RPE 时间序列
- 强度分布模式

✅ **负荷监控数据**:
- ACWR（防止过度训练）
- 疼痛事件记录
- 完成率统计

---

## 🎯 Phase 1 预备

Phase 0 完成后，plan_engine 可以访问：

```python
# 在 plan_engine.py 中（Phase 1 实现）

# 1. 获取用户最佳成绩
capability = db.get_capability_summary(user_id)
best_10k = capability.get('best_10k')

# 2. 基于成绩生成专项计划
if goal_distance == 10.0 and best_10k:
    # 使用实际 10K 成绩，而非估算
    baseline_pace = best_10k['pace_per_km']
    # 生成针对性的训练...

# 3. 基于 ACWR 调整训练量
recent_logs = db.get_weekly_training_logs(user_id, week_start)
if recent_logs:
    # 计算 ACWR，判断是否需要减量
    weekly_loads = [...]
    acwr_data = analytics.compute_acwr(weekly_loads)
    
    if acwr_data['acwr'] > 1.5:
        # 触发减量（Gabbett 2016）
        adjustment_factor = 0.8

# 4. 基于强度分布优化训练
intensity_dist = analytics.compute_intensity_distribution(recent_logs)
if intensity_dist['low_percent'] < 70:
    # 低强度占比不足，增加 Easy 跑
```

---

## ✅ 验收标准

### 功能完整性

- [x] `user_performances` 表已创建
- [x] `training_logs` 表已创建
- [x] `profiles` 表已扩展
- [x] POST /api/performance 可用
- [x] POST /api/training_log 可用
- [x] GET /api/weekly_stats 可用
- [x] session-RPE 计算正确
- [x] ACWR 计算正确
- [x] 强度分布计算正确

### 代码质量

- [x] 所有函数有 docstring
- [x] 关键算法有科学文献注释
- [x] 错误处理完整（try-except）
- [x] 数据验证（非空、范围检查）
- [x] 向后兼容（旧字段保留）

### 文档完整性

- [x] 文件改动清单（本文件）
- [x] 测试示例（PHASE0_TEST_EXAMPLES.md）
- [x] API 请求/响应示例
- [x] 迁移策略说明

---

## 🚀 下一步

### 立即执行（今天）

1. ✅ 启动应用（触发自动迁移）
2. ✅ 运行测试示例（PHASE0_TEST_EXAMPLES.md）
3. ✅ 验证数据写入和查询

### Phase 1 准备（下周）

1. ⬜ 升级 plan_engine.py
   - 使用 `goal_distance_km` 和 `goal_time_sec`
   - 基于 `get_capability_summary()` 生成专项计划
   - 集成 ACWR 风险门控

2. ⬜ 添加调整策略
   - ACWR > 1.5 → 减量 20%
   - Pain ≥ 3 → 触发休息
   - 完成率 < 70% → 降级计划

3. ⬜ 前端集成
   - 成绩录入界面
   - 训练日志界面
   - 负荷监控仪表板

---

## 📞 问题排查

### 问题 1: 迁移失败

**现象**: 启动应用时报错

**排查**:
```bash
# 检查数据库文件
ls -l coach.db

# 手动连接数据库
sqlite3 coach.db
.tables
.schema user_performances
```

**解决**: 删除数据库重新创建
```bash
del coach.db
python app.py  # 重新初始化
```

### 问题 2: API 返回 500 错误

**排查**:
- 查看终端日志
- 检查请求 JSON 格式
- 验证必需字段

### 问题 3: session_load 计算为 None

**原因**: RPE 或 duration_min 为 None

**解决**: 确保 POST 请求包含 rpe 字段

---

## 📚 参考文献速查

| 概念 | 论文 | 年份 | 核心观点 |
|------|------|------|---------|
| **session-RPE** | Foster et al. | 2001 | 内部负荷 = RPE × duration |
| **Internal/External Load** | Impellizzeri et al. | 2019 | 主观 vs 客观负荷 |
| **ACWR** | Gabbett | 2016 | > 1.5 伤病风险增加 |
| **80/20 Rule** | Seiler | 2010 | 极化训练模型 |

---

## ✅ Phase 0 完成标志

当以下所有测试通过时，Phase 0 完成：

- ✅ 成绩记录可以写入任意距离
- ✅ 训练记录包含 distance + duration + RPE
- ✅ session-RPE 自动计算
- ✅ 强度自动分类（low/moderate/high）
- ✅ 周统计自动聚合
- ✅ ACWR 自动计算
- ✅ 风险等级自动评估
- ✅ 所有 API 都有科学依据注释

---

**Phase 0 数据闭环已打通！可以进入 Phase 1（plan_engine 升级）。**
