# Phase 0 自测方法

## 1. 启动应用

```bash
cd d:\Running_app\Running_Couch
python app.py
```

确保启动时无报错，迁移会自动执行（`db.run_migrations()`）。

---

## 2. 用 curl 提交数据并验证写入

### 2.1 先获取 session（浏览器访问一次首页，或用 curl 带 cookie）

以下 API 依赖 `session["user_id"]`，需先访问首页以创建默认用户并得到 session cookie。

```bash
# 获取 cookie（保存到 cookie.txt）
curl -c cookie.txt -b cookie.txt "http://127.0.0.1:5000/"
```

### 2.2 POST /api/recovery

```bash
curl -b cookie.txt -X POST "http://127.0.0.1:5000/api/recovery" \
  -H "Content-Type: application/json" \
  -d "{\"date\":\"2025-01-20\",\"sleep_hours\":7.5,\"sleep_quality\":4,\"stress_level\":2}"
```

期望：`{"ok": true, "date": "2025-01-20"}`

### 2.3 POST /api/availability

```bash
curl -b cookie.txt -X POST "http://127.0.0.1:5000/api/availability" \
  -H "Content-Type: application/json" \
  -d "{\"constraints\":{\"identity_type\":\"employed\",\"max_session_min\":45,\"allow_split\":true,\"preferred_days_per_week\":4},\"windows\":[{\"weekday\":1,\"start_time\":\"07:00\",\"end_time\":\"08:00\",\"is_active\":true}]}"
```

期望：`{"ok": true}`

### 2.4 POST /api/injury

```bash
curl -b cookie.txt -X POST "http://127.0.0.1:5000/api/injury" \
  -H "Content-Type: application/json" \
  -d "{\"start_date\":\"2025-01-15\",\"injury_type\":\"ankle\",\"severity\":\"mild\",\"allow_run\":false,\"rehab_goal\":\"health\"}"
```

期望：`{"ok": true, "id": 1}`

### 2.5 POST /api/session

```bash
curl -b cookie.txt -X POST "http://127.0.0.1:5000/api/session" \
  -H "Content-Type: application/json" \
  -d "{\"date\":\"2025-01-20\",\"activity_type\":\"run\",\"distance_km\":5.2,\"duration_min\":32,\"rpe\":5}"
```

期望：`{"ok": true, "id": 1}`

---

## 3. SQLite 查询验证写入

```bash
cd d:\Running_app\Running_Couch
sqlite3 coach.db
```

```sql
-- 迁移版本
SELECT * FROM schema_version;

-- Phase 0 表
.tables

-- 恢复
SELECT * FROM daily_recovery;

-- 约束
SELECT * FROM profile_constraints;

-- 可用时间
SELECT * FROM weekly_availability;

-- 伤病
SELECT * FROM injury_status;

-- 训练记录
SELECT * FROM training_session;
```

---

## 4. 生成一次计划后验证 plan_decision_log

1. 浏览器打开 http://127.0.0.1:5000/
2. 填写表单并点击「生成计划（日历）」，或点击「（如果已填过）直接生成」
3. 在 sqlite3 中执行：

```sql
SELECT id, user_id, plan_date, context_json, rules_json, explanation, created_at
FROM plan_decision_log
ORDER BY id DESC LIMIT 1;
```

应能看到一条记录：`plan_date` 为今日，`context_json` 含 profile 与 tid_context，`rules_json` 含调整参数（若有）。

---

## 5. 页面表单提交与回显

1. 打开 http://127.0.0.1:5000/
2. 在「D. 恢复与时间约束」中填写：睡眠时长、睡眠质量、压力水平、身份类型、勾选「接受拆分训练」、选择星期与开始/结束时间
3. 点击「生成计划（日历）」提交
4. 再次打开首页（或从计划页返回首页）：应能看到刚才填写的恢复与时间约束被回显
