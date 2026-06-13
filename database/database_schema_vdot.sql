-- ============================================================================
-- VDOT-based Training System Database Schema
-- ============================================================================
-- 
-- 设计原则：
-- 1. 存储用户的历史成绩和 VDOT 评分
-- 2. 存储生成的训练计划及其科学依据（可解释性）
-- 3. 存储训练执行反馈（session-RPE, 疼痛, ACWR）
-- 4. 支持负荷监控和自适应调整
--
-- 参考文献：
-- - Foster et al. (2001) - session-RPE 监控
-- - Gabbett (2016) - ACWR 伤病预防
-- ============================================================================

-- 用户历史成绩表
CREATE TABLE IF NOT EXISTS user_performances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    distance_km REAL NOT NULL,           -- 距离（公里）
    time_seconds INTEGER NOT NULL,       -- 用时（秒）
    performance_date TEXT NOT NULL,      -- 成绩日期 (ISO format)
    vdot_score REAL,                     -- 计算得出的 VDOT 值
    reliability REAL DEFAULT 1.0,        -- 可信度 (0-1)
    source TEXT,                         -- 来源：race/training/test
    notes TEXT,                          -- 备注
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX idx_user_performances_user_date ON user_performances(user_id, performance_date DESC);
CREATE INDEX idx_user_performances_vdot ON user_performances(user_id, vdot_score DESC);

-- VDOT 评分历史表（追踪能力变化）
CREATE TABLE IF NOT EXISTS vdot_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    vdot_score REAL NOT NULL,
    assessment_date TEXT NOT NULL,       -- 评估日期
    based_on_performance_id INTEGER,     -- 基于哪次成绩
    confidence REAL DEFAULT 1.0,         -- 置信度
    notes TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (based_on_performance_id) REFERENCES user_performances(id)
);

CREATE INDEX idx_vdot_history_user_date ON vdot_history(user_id, assessment_date DESC);

-- 训练强度区间表
CREATE TABLE IF NOT EXISTS training_zones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    vdot_score REAL NOT NULL,
    zone_name TEXT NOT NULL,            -- easy/marathon/threshold/interval/repetition
    pace_min_sec_per_km INTEGER NOT NULL,  -- 最慢配速（秒/km）
    pace_max_sec_per_km INTEGER NOT NULL,  -- 最快配速（秒/km）
    hr_min INTEGER,                      -- 心率下限
    hr_max INTEGER,                      -- 心率上限
    rpe INTEGER,                         -- 主观强度 (1-10)
    purpose TEXT,                        -- 训练目的
    valid_from TEXT NOT NULL,            -- 生效日期
    valid_until TEXT,                    -- 失效日期
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX idx_training_zones_user_valid ON training_zones(user_id, valid_from, valid_until);

-- VDOT 训练计划表（增强版 plans 表）
CREATE TABLE IF NOT EXISTS vdot_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    plan_id TEXT NOT NULL,              -- 计划唯一标识
    goal_distance_km REAL NOT NULL,     -- 目标距离
    goal_time_seconds INTEGER,          -- 目标时间（可选）
    current_vdot REAL NOT NULL,         -- 起始 VDOT
    target_vdot REAL NOT NULL,          -- 目标 VDOT
    start_date TEXT NOT NULL,
    weeks INTEGER NOT NULL,
    weekly_days INTEGER DEFAULT 4,
    plan_json TEXT NOT NULL,            -- 完整计划 JSON
    explanation_json TEXT NOT NULL,     -- 每周解释 JSON
    scientific_basis TEXT,              -- 科学依据（引用论文）
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    UNIQUE(user_id, plan_id)
);

CREATE INDEX idx_vdot_plans_user_plan ON vdot_plans(user_id, plan_id);
CREATE INDEX idx_vdot_plans_start_date ON vdot_plans(start_date DESC);

-- 训练计划周详情表
CREATE TABLE IF NOT EXISTS vdot_plan_weeks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id TEXT NOT NULL,
    week_number INTEGER NOT NULL,
    phase TEXT NOT NULL,                -- base/build/peak/taper
    target_volume_km REAL NOT NULL,     -- 目标周跑量
    target_duration_min INTEGER NOT NULL,
    workouts_json TEXT NOT NULL,        -- 本周训练 JSON array
    explanation TEXT NOT NULL,          -- 本周训练解释（自然语言）
    scientific_rationale TEXT,          -- 科学理由
    created_at TEXT NOT NULL,
    FOREIGN KEY (plan_id) REFERENCES vdot_plans(plan_id) ON DELETE CASCADE,
    UNIQUE(plan_id, week_number)
);

CREATE INDEX idx_vdot_plan_weeks_plan ON vdot_plan_weeks(plan_id, week_number);

-- 训练执行记录表（增强版 workout_logs）
CREATE TABLE IF NOT EXISTS vdot_workout_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    plan_id TEXT,
    workout_id TEXT NOT NULL,
    workout_date TEXT NOT NULL,
    
    -- 计划内容
    planned_type TEXT NOT NULL,         -- easy/threshold/interval/etc.
    planned_zone TEXT NOT NULL,
    planned_distance_km REAL,
    planned_duration_min INTEGER,
    planned_pace_sec_per_km INTEGER,
    
    -- 实际执行
    actual_distance_km REAL,
    actual_duration_min INTEGER,
    actual_avg_pace_sec_per_km INTEGER,
    actual_avg_hr INTEGER,
    
    -- 主观反馈
    session_rpe INTEGER,                -- session-RPE (Foster 2001)
    perceived_exertion INTEGER,         -- RPE 1-10
    pain_score INTEGER,                 -- 疼痛评分 0-10
    pain_area TEXT,
    fatigue_level INTEGER,              -- 疲劳程度 1-10
    
    -- 状态
    completion_status TEXT,             -- completed/partial/skipped/missed
    notes TEXT,
    
    -- 计算字段
    internal_load INTEGER,              -- session-RPE × duration (Foster 2001)
    training_stress_score REAL,         -- TSS 评分（可选）
    
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (plan_id) REFERENCES vdot_plans(plan_id) ON DELETE SET NULL,
    UNIQUE(user_id, workout_id)
);

CREATE INDEX idx_vdot_workout_logs_user_date ON vdot_workout_logs(user_id, workout_date DESC);
CREATE INDEX idx_vdot_workout_logs_plan ON vdot_workout_logs(plan_id, workout_date);

-- 负荷监控表（ACWR 计算）
CREATE TABLE IF NOT EXISTS load_monitoring (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    week_start_date TEXT NOT NULL,
    
    -- 急性负荷（近 1 周）
    acute_load_km REAL NOT NULL,       -- 距离负荷
    acute_load_internal INTEGER NOT NULL,  -- 内部负荷（session-RPE）
    acute_duration_min INTEGER NOT NULL,
    
    -- 慢性负荷（近 4 周平均）
    chronic_load_km REAL NOT NULL,
    chronic_load_internal INTEGER NOT NULL,
    chronic_duration_min INTEGER NOT NULL,
    
    -- ACWR（急性/慢性负荷比）
    acwr_distance REAL NOT NULL,
    acwr_internal REAL NOT NULL,
    acwr_duration REAL NOT NULL,
    
    -- 风险评估
    risk_level TEXT NOT NULL,           -- low/moderate/high/very_high
    risk_explanation TEXT,
    
    -- 统计数据
    workouts_completed INTEGER NOT NULL,
    workouts_planned INTEGER NOT NULL,
    completion_rate REAL NOT NULL,
    avg_session_rpe REAL,
    pain_incidents INTEGER,            -- 疼痛事件数
    
    created_at TEXT NOT NULL,
    
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    UNIQUE(user_id, week_start_date)
);

CREATE INDEX idx_load_monitoring_user_date ON load_monitoring(user_id, week_start_date DESC);
CREATE INDEX idx_load_monitoring_risk ON load_monitoring(user_id, risk_level);

-- 训练调整记录表
CREATE TABLE IF NOT EXISTS training_adjustments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    plan_id TEXT NOT NULL,
    week_number INTEGER NOT NULL,
    adjustment_date TEXT NOT NULL,
    
    -- 触发原因
    trigger_type TEXT NOT NULL,         -- acwr_high/pain/rpe_high/completion_low
    trigger_value REAL,
    trigger_threshold REAL,
    
    -- 调整内容
    adjustment_type TEXT NOT NULL,      -- reduce_volume/reduce_intensity/add_rest/modify_workout
    original_plan_json TEXT NOT NULL,
    adjusted_plan_json TEXT NOT NULL,
    
    -- 解释
    reason TEXT NOT NULL,               -- 自然语言解释为何调整
    scientific_basis TEXT,              -- 引用文献
    
    -- 结果（后续填写）
    effectiveness TEXT,                 -- 调整效果评估
    
    created_at TEXT NOT NULL,
    
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (plan_id) REFERENCES vdot_plans(plan_id) ON DELETE CASCADE
);

CREATE INDEX idx_training_adjustments_user_plan ON training_adjustments(user_id, plan_id, week_number);

-- 训练洞察表（AI 生成的建议）
CREATE TABLE IF NOT EXISTS training_insights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    insight_date TEXT NOT NULL,
    insight_type TEXT NOT NULL,         -- progress/warning/suggestion/achievement
    
    -- 洞察内容
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    data_points_json TEXT,              -- 支撑数据
    
    -- 建议
    recommendation TEXT,
    action_required BOOLEAN DEFAULT 0,
    priority TEXT,                      -- low/medium/high
    
    -- 状态
    status TEXT DEFAULT 'active',       -- active/acknowledged/acted/dismissed
    user_response TEXT,
    
    created_at TEXT NOT NULL,
    acknowledged_at TEXT,
    
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX idx_training_insights_user_date ON training_insights(user_id, insight_date DESC);
CREATE INDEX idx_training_insights_status ON training_insights(user_id, status);

-- ============================================================================
-- 视图：用户当前训练状态
-- ============================================================================

CREATE VIEW IF NOT EXISTS v_user_training_status AS
SELECT 
    u.id AS user_id,
    u.name,
    -- 最新 VDOT
    (SELECT vdot_score FROM vdot_history 
     WHERE user_id = u.id 
     ORDER BY assessment_date DESC LIMIT 1) AS current_vdot,
    -- 最新成绩
    (SELECT distance_km || 'km in ' || time_seconds || 's' 
     FROM user_performances 
     WHERE user_id = u.id 
     ORDER BY performance_date DESC LIMIT 1) AS latest_performance,
    -- 当前计划
    (SELECT plan_id FROM vdot_plans 
     WHERE user_id = u.id 
     ORDER BY created_at DESC LIMIT 1) AS active_plan_id,
    -- 本周负荷
    (SELECT acute_load_km FROM load_monitoring 
     WHERE user_id = u.id 
     ORDER BY week_start_date DESC LIMIT 1) AS this_week_km,
    -- 本周 ACWR
    (SELECT acwr_internal FROM load_monitoring 
     WHERE user_id = u.id 
     ORDER BY week_start_date DESC LIMIT 1) AS current_acwr,
    -- 风险等级
    (SELECT risk_level FROM load_monitoring 
     WHERE user_id = u.id 
     ORDER BY week_start_date DESC LIMIT 1) AS risk_level
FROM users u;

-- ============================================================================
-- 视图：训练计划进度
-- ============================================================================

CREATE VIEW IF NOT EXISTS v_plan_progress AS
SELECT 
    vp.plan_id,
    vp.user_id,
    vp.goal_distance_km,
    vp.goal_time_seconds,
    vp.current_vdot,
    vp.target_vdot,
    vp.weeks AS total_weeks,
    -- 已完成周数
    (SELECT COUNT(DISTINCT week_number) 
     FROM vdot_plan_weeks 
     WHERE plan_id = vp.plan_id) AS weeks_defined,
    -- 已执行训练数
    (SELECT COUNT(*) 
     FROM vdot_workout_logs 
     WHERE plan_id = vp.plan_id 
     AND completion_status = 'completed') AS workouts_completed,
    -- 总训练数
    (SELECT SUM(json_array_length(workouts_json)) 
     FROM vdot_plan_weeks 
     WHERE plan_id = vp.plan_id) AS workouts_planned,
    -- 完成率
    CAST((SELECT COUNT(*) 
     FROM vdot_workout_logs 
     WHERE plan_id = vp.plan_id 
     AND completion_status = 'completed') AS REAL) / 
    NULLIF((SELECT SUM(json_array_length(workouts_json)) 
     FROM vdot_plan_weeks 
     WHERE plan_id = vp.plan_id), 0) AS completion_rate
FROM vdot_plans vp;

-- ============================================================================
-- 示例数据插入（用于测试）
-- ============================================================================

-- 插入示例用户成绩
-- INSERT INTO user_performances (user_id, distance_km, time_seconds, performance_date, vdot_score, source, created_at)
-- VALUES 
--     (1, 10.0, 3300, '2025-12-01', 45.0, 'race', datetime('now')),
--     (1, 5.0, 1530, '2025-11-15', 44.5, 'training', datetime('now'));

-- 插入示例 VDOT 历史
-- INSERT INTO vdot_history (user_id, vdot_score, assessment_date, based_on_performance_id, created_at)
-- VALUES 
--     (1, 45.0, '2025-12-01', 1, datetime('now'));

-- ============================================================================
-- 查询示例
-- ============================================================================

-- 查询用户的 VDOT 进步曲线
-- SELECT assessment_date, vdot_score 
-- FROM vdot_history 
-- WHERE user_id = 1 
-- ORDER BY assessment_date;

-- 查询本周负荷和风险
-- SELECT * 
-- FROM load_monitoring 
-- WHERE user_id = 1 
-- AND week_start_date >= date('now', '-7 days');

-- 查询需要调整的训练
-- SELECT * 
-- FROM training_adjustments 
-- WHERE user_id = 1 
-- ORDER BY adjustment_date DESC;
