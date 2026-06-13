"""
数据库模块：SQLite 数据闭环实现

设计原则：
1. 使用两条正交维度：capacity_profile（训练能力画像）和 data_profile（数据观测能力）
2. 支持「计划 → 训练日志 → 周度统计 → 自动调整下一周」的完整闭环
3. 所有设计必须能在 SQLite 中落地，且后续可用于论文/报告分析
"""

import sqlite3
import json
import datetime as dt
from typing import Optional, Dict, List, Any
from pathlib import Path


# 数据库文件路径（项目根目录）
DB_PATH = Path(__file__).parent / "coach.db"


def get_db_connection():
    """获取数据库连接（使用 context manager）"""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row  # 使查询结果可通过列名访问
    return conn



def _require_lastrowid(cursor: sqlite3.Cursor) -> int:
    """Return an INSERT row id as int, or raise if unavailable."""
    row_id = cursor.lastrowid
    if row_id is None:
        raise RuntimeError("Insert succeeded but cursor.lastrowid is None.")
    return int(row_id)
def init_db():
    """
    初始化数据库，创建所有必需的表。
    
    表结构说明：
    - users: 用户基本信息
    - profiles: 用户画像（capacity_profile / data_profile / preferences，JSON 存储）
    - plans: 训练计划（每周一条，plan_json 包含 workout_id）
    - workout_logs: 训练日志（planned vs actual + RPE + pain + status）
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # 创建 users 表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        
        # 创建 profiles 表
        # 设计说明：使用 JSON 存储 capacity_profile、data_profile 和 preferences
        # 原因：
        # 1. 这两个维度是正交的，结构可能随算法演进而变化
        # 2. JSON 便于存储嵌套结构（如心率区间、目标等）
        # 3. 便于后续扩展新的画像维度而不修改表结构
        # 4. SQLite 的 JSON1 扩展支持 JSON 查询，便于分析
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                capacity_profile TEXT NOT NULL,
                data_profile TEXT NOT NULL,
                preferences TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                UNIQUE(user_id)
            )
        """)
        
        # 创建 plans 表
        # 设计说明：每周一条记录，plan_json 包含完整的训练计划
        # plan_json 中每个 workout 必须包含唯一的 workout_id，用于与 workout_logs 关联
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS plans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                week_start TEXT NOT NULL,
                plan_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                UNIQUE(user_id, week_start)
            )
        """)
        
        # 创建 workout_logs 表
        # 设计说明：
        # 1. workout_id 作为唯一绑定：同一个计划中的 workout 需要唯一标识
        #    格式建议："{week_start}_{date}_{index}" 或 UUID
        #    这样即使计划被修改，历史日志仍能通过 workout_id 追溯
        # 2. planned_json 与 actual_json 分离的意义：
        #    - 便于对比分析：计划 vs 实际执行情况
        #    - 支持自适应调整：基于实际执行情况调整下一周计划
        #    - 支持可解释性：记录为什么调整（基于哪些数据）
        #    - 便于论文/报告分析：可以计算完成率、偏差等指标
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS workout_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                workout_id TEXT NOT NULL,
                date TEXT NOT NULL,
                planned_json TEXT NOT NULL,
                actual_json TEXT,
                status TEXT NOT NULL,
                rpe INTEGER,
                pain_score INTEGER,
                pain_area TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                UNIQUE(user_id, workout_id)
            )
        """)
        
        # 创建索引以提高查询性能
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_profiles_user_id ON profiles(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_plans_user_id ON plans(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_plans_week_start ON plans(week_start)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_user_id ON workout_logs(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_workout_id ON workout_logs(workout_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_date ON workout_logs(date)")
        
        conn.commit()


def get_or_create_default_user() -> int:
    """
    获取或创建默认用户。
    
    返回：
        int: 用户 ID
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # 查找默认用户（name = "Default User"）
        cursor.execute("SELECT id FROM users WHERE name = ?", ("Default User",))
        row = cursor.fetchone()
        
        if row:
            return row["id"]
        
        # 创建新用户
        now = dt.datetime.now().isoformat()
        cursor.execute(
            "INSERT INTO users (name, created_at) VALUES (?, ?)",
            ("Default User", now)
        )
        conn.commit()
        return _require_lastrowid(cursor)


def upsert_profile(
    user_id: int,
    capacity_json: Dict[str, Any],
    data_json: Dict[str, Any],
    prefs_json: Dict[str, Any]
) -> None:
    """
    插入或更新用户画像。
    
    参数：
        user_id: 用户 ID
        capacity_json: 训练能力画像（如：current_weekly_km, longest_run_km, current_5k_time_sec）
        data_json: 数据观测能力（如：是否有心率设备、是否有阈值数据等）
        prefs_json: 用户偏好（如：weekly_days, long_run_day, injury_risk 等）
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        capacity_str = json.dumps(capacity_json, ensure_ascii=False)
        data_str = json.dumps(data_json, ensure_ascii=False)
        prefs_str = json.dumps(prefs_json, ensure_ascii=False)
        now = dt.datetime.now().isoformat()
        
        cursor.execute("""
            INSERT INTO profiles (user_id, capacity_profile, data_profile, preferences, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                capacity_profile = excluded.capacity_profile,
                data_profile = excluded.data_profile,
                preferences = excluded.preferences,
                updated_at = excluded.updated_at
        """, (user_id, capacity_str, data_str, prefs_str, now))
        
        conn.commit()


def get_profile(user_id: int) -> Optional[Dict[str, Any]]:
    """
    获取用户画像。
    
    参数：
        user_id: 用户 ID
    
    返回：
        Dict 包含 capacity_profile, data_profile, preferences（均为解析后的 JSON），
        如果不存在则返回 None
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute(
            "SELECT capacity_profile, data_profile, preferences FROM profiles WHERE user_id = ?",
            (user_id,)
        )
        row = cursor.fetchone()
        
        if not row:
            return None
        
        return {
            "capacity_profile": json.loads(row["capacity_profile"]),
            "data_profile": json.loads(row["data_profile"]),
            "preferences": json.loads(row["preferences"])
        }


def save_plan(user_id: int, week_start: str, plan_dict: Dict[str, Any], plan_id: str = "default") -> None:
    """
    保存训练计划。
    
    参数：
        user_id: 用户 ID
        week_start: 周开始日期（ISO 格式字符串，如 "2025-01-20"）
        plan_dict: 计划字典（必须包含 workouts，每个 workout 必须包含 workout_id）
        plan_id: 课表 ID（默认为 "default"）
    
    注意：
        plan_dict 中的每个 workout 必须包含唯一的 workout_id，用于与 workout_logs 关联
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        plan_str = json.dumps(plan_dict, ensure_ascii=False)
        now = dt.datetime.now().isoformat()
        
        # 表约束为 UNIQUE(user_id, week_start)，同一用户同一周只能有一条记录。
        # 先按 (user_id, week_start) 删除，再插入，避免重复生成同一周时的 UNIQUE 冲突。
        cursor.execute("""
            DELETE FROM plans 
            WHERE user_id = ? AND week_start = ?
        """, (user_id, week_start))
        
        cursor.execute("""
            INSERT INTO plans (user_id, week_start, plan_json, plan_id, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, week_start, plan_str, plan_id, now))
        
        conn.commit()


def get_plan(user_id: int, week_start: str, plan_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    获取训练计划。
    
    参数：
        user_id: 用户 ID
        week_start: 周开始日期（ISO 格式字符串）
        plan_id: 课表 ID（可选，如果不指定则获取当前活跃课表）
    
    返回：
        解析后的计划字典，如果不存在则返回 None
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        if plan_id is None:
            plan_id = get_active_plan_id(user_id) or "default"
        
        cursor.execute(
            "SELECT plan_json FROM plans WHERE user_id = ? AND week_start = ? AND plan_id = ?",
            (user_id, week_start, plan_id)
        )
        row = cursor.fetchone()
        
        if not row:
            return None
        
        return json.loads(row["plan_json"])


def upsert_workout_log(
    user_id: int,
    workout_id: str,
    date: str,
    planned_json: Dict[str, Any],
    actual_json: Optional[Dict[str, Any]],
    status: str,
    rpe: Optional[int] = None,
    pain_score: Optional[int] = None,
    pain_area: Optional[str] = None
) -> None:
    """
    插入或更新训练日志。
    
    参数：
        user_id: 用户 ID
        workout_id: 训练课唯一标识（必须与 plans 表中的 workout_id 对应）
        date: 训练日期（ISO 格式字符串）
        planned_json: 计划内容（JSON 字典）
        actual_json: 实际执行内容（JSON 字典，可为 None）
        status: 状态（如 "completed", "skipped", "partial"）
        rpe: 主观运动强度评分（1-10，可选）
        pain_score: 疼痛评分（0-10，可选）
        pain_area: 疼痛部位（文本，可选）
    
    注意：
        - planned_json 与 actual_json 分离，便于对比分析和自适应调整
        - workout_id 作为唯一绑定，确保日志与计划中的 workout 正确关联
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        planned_str = json.dumps(planned_json, ensure_ascii=False)
        actual_str = json.dumps(actual_json, ensure_ascii=False) if actual_json else None
        now = dt.datetime.now().isoformat()
        
        cursor.execute("""
            INSERT INTO workout_logs (
                user_id, workout_id, date, planned_json, actual_json,
                status, rpe, pain_score, pain_area, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, workout_id) DO UPDATE SET
                date = excluded.date,
                planned_json = excluded.planned_json,
                actual_json = excluded.actual_json,
                status = excluded.status,
                rpe = excluded.rpe,
                pain_score = excluded.pain_score,
                pain_area = excluded.pain_area,
                updated_at = excluded.updated_at
        """, (
            user_id, workout_id, date, planned_str, actual_str,
            status, rpe, pain_score, pain_area, now, now
        ))
        
        conn.commit()


def get_logs_by_week(user_id: int, week_start: str) -> List[Dict[str, Any]]:
    """
    获取指定周的所有训练日志。
    
    参数：
        user_id: 用户 ID
        week_start: 周开始日期（ISO 格式字符串）
    
    返回：
        训练日志列表，每个元素包含所有字段（JSON 字段已解析）
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # 计算周结束日期
        week_start_date = dt.date.fromisoformat(week_start)
        week_end_date = week_start_date + dt.timedelta(days=6)
        week_end = week_end_date.isoformat()
        
        cursor.execute("""
            SELECT 
                id, user_id, workout_id, date, planned_json, actual_json,
                status, rpe, pain_score, pain_area, created_at, updated_at
            FROM workout_logs
            WHERE user_id = ? AND date >= ? AND date <= ?
            ORDER BY date ASC
        """, (user_id, week_start, week_end))
        
        rows = cursor.fetchall()
        
        result = []
        for row in rows:
            result.append({
                "id": row["id"],
                "user_id": row["user_id"],
                "workout_id": row["workout_id"],
                "date": row["date"],
                "planned_json": json.loads(row["planned_json"]),
                "actual_json": json.loads(row["actual_json"]) if row["actual_json"] else None,
                "status": row["status"],
                "rpe": row["rpe"],
                "pain_score": row["pain_score"],
                "pain_area": row["pain_area"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"]
            })
        
        return result


# ========== 扩展函数（便于后续使用） ==========

def get_all_plans(user_id: int, plan_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    获取用户的所有训练计划（按周开始日期排序）。
    
    参数：
        user_id: 用户 ID
        plan_id: 课表 ID（可选，如果不指定则获取当前活跃课表）
    
    返回：
        计划列表，每个元素包含 week_start 和 plan_json（已解析）
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        if plan_id is None:
            plan_id = get_active_plan_id(user_id) or "default"
        
        cursor.execute("""
            SELECT week_start, plan_json
            FROM plans
            WHERE user_id = ? AND plan_id = ?
            ORDER BY week_start ASC
        """, (user_id, plan_id))
        
        rows = cursor.fetchall()
        
        return [
            {
                "week_start": row["week_start"],
                "plan": json.loads(row["plan_json"])
            }
            for row in rows
        ]


def get_logs_by_date_range(
    user_id: int,
    start_date: str,
    end_date: str
) -> List[Dict[str, Any]]:
    """
    获取指定日期范围内的所有训练日志。
    
    参数：
        user_id: 用户 ID
        start_date: 开始日期（ISO 格式字符串）
        end_date: 结束日期（ISO 格式字符串）
    
    返回：
        训练日志列表
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT 
                id, user_id, workout_id, date, planned_json, actual_json,
                status, rpe, pain_score, pain_area, created_at, updated_at
            FROM workout_logs
            WHERE user_id = ? AND date >= ? AND date <= ?
            ORDER BY date ASC
        """, (user_id, start_date, end_date))
        
        rows = cursor.fetchall()
        
        result = []
        for row in rows:
            result.append({
                "id": row["id"],
                "user_id": row["user_id"],
                "workout_id": row["workout_id"],
                "date": row["date"],
                "planned_json": json.loads(row["planned_json"]),
                "actual_json": json.loads(row["actual_json"]) if row["actual_json"] else None,
                "status": row["status"],
                "rpe": row["rpe"],
                "pain_score": row["pain_score"],
                "pain_area": row["pain_area"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"]
            })
        
        return result


def delete_plan(user_id: int, week_start: str) -> bool:
    """
    删除指定周的训练计划。
    
    参数：
        user_id: 用户 ID
        week_start: 周开始日期（ISO 格式字符串）
    
    返回：
        是否成功删除（True 表示删除成功，False 表示计划不存在）
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute(
            "DELETE FROM plans WHERE user_id = ? AND week_start = ?",
            (user_id, week_start)
        )
        
        conn.commit()
        return cursor.rowcount > 0


def delete_all_plans(user_id: int) -> int:
    """
    删除用户的所有训练计划。
    
    参数：
        user_id: 用户 ID
    
    返回：
        删除的计划数量
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute(
            "DELETE FROM plans WHERE user_id = ?",
            (user_id,)
        )
        
        conn.commit()
        return cursor.rowcount


# ========== 多课表管理函数 ==========

def create_plan_metadata(
    user_id: int,
    plan_id: str,
    plan_name: str,
    goal_type: str,
    goal_value: Optional[float] = None,
    goal_unit: Optional[str] = None,
    deadline_weeks: Optional[int] = None,
    race_date: Optional[str] = None,
    is_active: bool = False
) -> None:
    """
    创建课表元数据。
    
    参数：
        user_id: 用户 ID
        plan_id: 课表唯一标识
        plan_name: 课表名称
        goal_type: 目标类型（weekly_km, distance_event, time_5k, race_plan）
        goal_value: 目标值
        goal_unit: 目标单位
        deadline_weeks: 截止周数
        race_date: 比赛日期（如果是赛事课表）
        is_active: 是否为当前活跃课表
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        now = dt.datetime.now().isoformat()
        
        cursor.execute("""
            INSERT INTO plan_metadata (
                user_id, plan_id, plan_name, goal_type, goal_value, goal_unit,
                deadline_weeks, race_date, is_active, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, plan_id) DO UPDATE SET
                plan_name = excluded.plan_name,
                goal_type = excluded.goal_type,
                goal_value = excluded.goal_value,
                goal_unit = excluded.goal_unit,
                deadline_weeks = excluded.deadline_weeks,
                race_date = excluded.race_date,
                is_active = excluded.is_active
        """, (
            user_id, plan_id, plan_name, goal_type, goal_value, goal_unit,
            deadline_weeks, race_date, 1 if is_active else 0, now
        ))
        
        conn.commit()


def get_all_plan_metadata(user_id: int) -> List[Dict[str, Any]]:
    """
    获取用户的所有课表元数据。
    
    参数：
        user_id: 用户 ID
    
    返回：
        课表元数据列表
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT 
                id, user_id, plan_id, plan_name, goal_type, goal_value, goal_unit,
                deadline_weeks, race_date, is_active, created_at
            FROM plan_metadata
            WHERE user_id = ?
            ORDER BY is_active DESC, created_at DESC
        """, (user_id,))
        
        rows = cursor.fetchall()
        
        result = []
        for row in rows:
            result.append({
                "id": row["id"],
                "user_id": row["user_id"],
                "plan_id": row["plan_id"],
                "plan_name": row["plan_name"],
                "goal_type": row["goal_type"],
                "goal_value": row["goal_value"],
                "goal_unit": row["goal_unit"],
                "deadline_weeks": row["deadline_weeks"],
                "race_date": row["race_date"],
                "is_active": bool(row["is_active"]),
                "created_at": row["created_at"]
            })
        
        return result


def get_active_plan_id(user_id: int) -> Optional[str]:
    """
    获取当前活跃的课表 ID。
    
    参数：
        user_id: 用户 ID
    
    返回：
        活跃课表的 plan_id，如果没有则返回 None
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute(
            "SELECT plan_id FROM plan_metadata WHERE user_id = ? AND is_active = 1 LIMIT 1",
            (user_id,)
        )
        row = cursor.fetchone()
        
        return row["plan_id"] if row else None


def set_active_plan(user_id: int, plan_id: str) -> bool:
    """
    设置活跃课表（会将其他课表设为非活跃）。
    
    参数：
        user_id: 用户 ID
        plan_id: 要激活的课表 ID
    
    返回：
        是否成功
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # 先将所有课表设为非活跃
        cursor.execute(
            "UPDATE plan_metadata SET is_active = 0 WHERE user_id = ?",
            (user_id,)
        )
        
        # 激活指定课表
        cursor.execute(
            "UPDATE plan_metadata SET is_active = 1 WHERE user_id = ? AND plan_id = ?",
            (user_id, plan_id)
        )
        
        conn.commit()
        return cursor.rowcount > 0


def delete_plan_by_id(user_id: int, plan_id: str) -> bool:
    """
    删除指定课表及其所有计划数据。
    
    参数：
        user_id: 用户 ID
        plan_id: 课表 ID
    
    返回：
        是否成功删除
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # 删除计划数据
        cursor.execute(
            "DELETE FROM plans WHERE user_id = ? AND plan_id = ?",
            (user_id, plan_id)
        )
        
        # 删除元数据
        cursor.execute(
            "DELETE FROM plan_metadata WHERE user_id = ? AND plan_id = ?",
            (user_id, plan_id)
        )
        
        conn.commit()
        return cursor.rowcount > 0


def check_plan_conflict(
    user_id: int,
    goal_type: str,
    goal_value: Optional[float],
    race_date: Optional[str]
) -> Optional[Dict[str, Any]]:
    """
    检查新课表是否与现有课表冲突。
    
    冲突规则：
    1. 周跑量目标：大目标包含小目标（如 30km 包含 20km），保留大的
    2. 距离目标：不同距离可以共存（如 5k 和 10k）
    3. 赛事目标：不同日期或不同距离可以共存
    
    参数：
        user_id: 用户 ID
        goal_type: 目标类型
        goal_value: 目标值
        race_date: 比赛日期
    
    返回：
        如果有冲突，返回冲突的课表信息；否则返回 None
    """
    existing_plans = get_all_plan_metadata(user_id)
    
    for plan in existing_plans:
        # 周跑量目标：检查是否被包含
        if goal_type == "weekly_km" and plan["goal_type"] == "weekly_km":
            if goal_value and plan["goal_value"]:
                # 如果新目标小于或等于现有目标，冲突
                if goal_value <= plan["goal_value"]:
                    return plan
        
        # 距离目标：相同距离冲突
        elif goal_type == "distance_event" and plan["goal_type"] == "distance_event":
            if goal_value and plan["goal_value"]:
                if abs(goal_value - plan["goal_value"]) < 0.1:  # 同一距离
                    return plan
        
        # 赛事目标：相同日期且相同距离冲突
        elif goal_type == "race_plan" and plan["goal_type"] == "race_plan":
            if race_date and plan["race_date"]:
                if race_date == plan["race_date"] and goal_value and plan["goal_value"]:
                    if abs(goal_value - plan["goal_value"]) < 0.1:
                        return plan
    
    return None


# ========== Phase 0: 迁移与扩展表 ==========

CURRENT_SCHEMA_VERSION = 3


def run_migrations() -> None:
    """
    使用 schema_version 管理版本号；每次启动时自动执行迁移（事务包裹），确保幂等。
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER NOT NULL PRIMARY KEY
                )
            """)
            cursor.execute("SELECT version FROM schema_version ORDER BY version DESC LIMIT 1")
            row = cursor.fetchone()
            current = int(row["version"]) if row else 0

            if current < 1:
                # Phase 0 表
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS training_session (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        date TEXT NOT NULL,
                        activity_type TEXT NOT NULL,
                        distance_km REAL,
                        duration_min REAL,
                        rpe INTEGER,
                        avg_hr INTEGER,
                        notes TEXT,
                        source TEXT,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    )
                """)
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_training_session_user_date ON training_session(user_id, date)")

                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS daily_recovery (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        date TEXT NOT NULL,
                        sleep_hours REAL,
                        sleep_quality INTEGER,
                        stress_level INTEGER,
                        fatigue_level INTEGER,
                        energy_availability INTEGER,
                        mood INTEGER,
                        soreness INTEGER,
                        notes TEXT,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                        UNIQUE(user_id, date)
                    )
                """)

                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS profile_constraints (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        identity_type TEXT,
                        max_session_min INTEGER,
                        allow_split INTEGER NOT NULL DEFAULT 0,
                        preferred_days_per_week INTEGER,
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                        UNIQUE(user_id)
                    )
                """)

                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS weekly_availability (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        weekday INTEGER NOT NULL,
                        start_time TEXT,
                        end_time TEXT,
                        max_session_min INTEGER,
                        is_active INTEGER NOT NULL DEFAULT 1,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    )
                """)
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_weekly_availability_user_weekday ON weekly_availability(user_id, weekday)")

                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS injury_status (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        start_date TEXT NOT NULL,
                        injury_type TEXT,
                        severity TEXT,
                        allow_run INTEGER NOT NULL DEFAULT 0,
                        rehab_goal TEXT,
                        notes TEXT,
                        end_date TEXT,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    )
                """)
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_injury_status_user_end ON injury_status(user_id, end_date)")

                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS plan_decision_log (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        plan_date TEXT NOT NULL,
                        context_json TEXT NOT NULL,
                        rules_json TEXT,
                        explanation TEXT,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    )
                """)
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_plan_decision_log_user_plan_date ON plan_decision_log(user_id, plan_date)")

                cursor.execute("INSERT OR REPLACE INTO schema_version (version) VALUES (1)")
            
            if current < 2:
                # Phase 1: 多课表支持
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS plan_metadata (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        plan_id TEXT NOT NULL,
                        plan_name TEXT NOT NULL,
                        goal_type TEXT NOT NULL,
                        goal_value REAL,
                        goal_unit TEXT,
                        deadline_weeks INTEGER,
                        race_date TEXT,
                        is_active INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                        UNIQUE(user_id, plan_id)
                    )
                """)
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_plan_metadata_user_active ON plan_metadata(user_id, is_active)")
                
                # 为 plans 表添加 plan_id 列（如果不存在）
                # 注意：SQLite 不支持 ALTER TABLE ADD COLUMN IF NOT EXISTS，需要先检查
                cursor.execute("PRAGMA table_info(plans)")
                columns = [row[1] for row in cursor.fetchall()]
                if "plan_id" not in columns:
                    cursor.execute("ALTER TABLE plans ADD COLUMN plan_id TEXT DEFAULT 'default'")
                
                # 更新旧数据：将现有计划标记为 'default' plan_id
                cursor.execute("UPDATE plans SET plan_id = 'default' WHERE plan_id IS NULL")
                
                # 为现有用户创建默认的 plan_metadata（如果有计划但没有元数据）
                cursor.execute("""
                    INSERT OR IGNORE INTO plan_metadata (user_id, plan_id, plan_name, goal_type, goal_value, is_active, created_at)
                    SELECT DISTINCT user_id, 'default', '默认课表', 'weekly_km', 20.0, 1, datetime('now')
                    FROM plans
                    WHERE plan_id = 'default'
                    AND NOT EXISTS (
                        SELECT 1 FROM plan_metadata 
                        WHERE plan_metadata.user_id = plans.user_id 
                        AND plan_metadata.plan_id = 'default'
                    )
                """)
                
                cursor.execute("INSERT OR REPLACE INTO schema_version (version) VALUES (2)")
            
            if current < 3:
                # Phase 0: 数据闭环升级
                # 参考：Impellizzeri et al. 2019 - Internal vs External Training Load
                
                # Performance 表：存储用户的跑步成绩记录
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS user_performances (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        distance_km REAL NOT NULL,
                        time_seconds INTEGER NOT NULL,
                        performance_date TEXT NOT NULL,
                        source TEXT DEFAULT 'training',
                        reliability REAL DEFAULT 1.0,
                        avg_hr INTEGER,
                        notes TEXT,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    )
                """)
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_user_performances_user_date ON user_performances(user_id, performance_date DESC)")
                
                # TrainingLog 增强表：存储详细的训练记录
                # 区别于 workout_logs（计划执行），这是独立的训练记录
                # 参考：Foster et al. 2001 - session-RPE 监控
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS training_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        training_date TEXT NOT NULL,
                        distance_km REAL NOT NULL,
                        duration_min REAL NOT NULL,
                        avg_pace_sec_per_km REAL,
                        avg_hr INTEGER,
                        rpe INTEGER,
                        pain_score INTEGER DEFAULT 0,
                        pain_area TEXT,
                        session_load REAL,
                        intensity_category TEXT,
                        notes TEXT,
                        source TEXT DEFAULT 'manual',
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    )
                """)
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_training_logs_user_date ON training_logs(user_id, training_date DESC)")
                
                # 为 profiles 表添加新字段（如果不存在）
                cursor.execute("PRAGMA table_info(profiles)")
                columns = [row[1] for row in cursor.fetchall()]
                
                if "goal_distance_km" not in columns:
                    cursor.execute("ALTER TABLE profiles ADD COLUMN goal_distance_km REAL")
                if "goal_time_sec" not in columns:
                    cursor.execute("ALTER TABLE profiles ADD COLUMN goal_time_sec INTEGER")
                
                cursor.execute("INSERT OR REPLACE INTO schema_version (version) VALUES (3)")
            
            conn.commit()
        except Exception:
            conn.rollback()
            raise


# ---------- Phase 0 CRUD ----------

def upsert_daily_recovery(
    user_id: int,
    date: str,
    sleep_hours: Optional[float] = None,
    sleep_quality: Optional[int] = None,
    stress_level: Optional[int] = None,
    fatigue_level: Optional[int] = None,
    energy_availability: Optional[int] = None,
    mood: Optional[int] = None,
    soreness: Optional[int] = None,
    notes: Optional[str] = None,
) -> None:
    now = dt.datetime.now().isoformat()
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO daily_recovery (user_id, date, sleep_hours, sleep_quality, stress_level, fatigue_level, energy_availability, mood, soreness, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, date) DO UPDATE SET
                sleep_hours = excluded.sleep_hours,
                sleep_quality = excluded.sleep_quality,
                stress_level = excluded.stress_level,
                fatigue_level = excluded.fatigue_level,
                energy_availability = excluded.energy_availability,
                mood = excluded.mood,
                soreness = excluded.soreness,
                notes = excluded.notes
        """, (user_id, date, sleep_hours, sleep_quality, stress_level, fatigue_level, energy_availability, mood, soreness, notes, now))
        conn.commit()


def get_daily_recovery(user_id: int, date: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT user_id, date, sleep_hours, sleep_quality, stress_level, fatigue_level, energy_availability, mood, soreness, notes, created_at FROM daily_recovery WHERE user_id = ? AND date = ?",
            (user_id, date)
        )
        row = cursor.fetchone()
        if not row:
            return None
        return dict(row)


def get_daily_recovery_range(user_id: int, start_date: str, end_date: str) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT user_id, date, sleep_hours, sleep_quality, stress_level, fatigue_level, energy_availability, mood, soreness, notes, created_at FROM daily_recovery WHERE user_id = ? AND date >= ? AND date <= ? ORDER BY date",
            (user_id, start_date, end_date)
        )
        return [dict(r) for r in cursor.fetchall()]


def upsert_profile_constraints(
    user_id: int,
    identity_type: Optional[str] = None,
    max_session_min: Optional[int] = None,
    allow_split: bool = False,
    preferred_days_per_week: Optional[int] = None,
) -> None:
    now = dt.datetime.now().isoformat()
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO profile_constraints (user_id, identity_type, max_session_min, allow_split, preferred_days_per_week, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                identity_type = excluded.identity_type,
                max_session_min = excluded.max_session_min,
                allow_split = excluded.allow_split,
                preferred_days_per_week = excluded.preferred_days_per_week,
                updated_at = excluded.updated_at
        """, (user_id, identity_type, max_session_min, 1 if allow_split else 0, preferred_days_per_week, now))
        conn.commit()


def get_profile_constraints(user_id: int) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT user_id, identity_type, max_session_min, allow_split, preferred_days_per_week, updated_at FROM profile_constraints WHERE user_id = ?",
            (user_id,)
        )
        row = cursor.fetchone()
        if not row:
            return None
        d = dict(row)
        d["allow_split"] = bool(d.get("allow_split"))
        return d


def set_weekly_availability(user_id: int, windows: List[Dict[str, Any]]) -> None:
    """替换该用户所有 weekly_availability 为 windows。每项需含 weekday, start_time, end_time, max_session_min(可选), is_active(可选)。"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM weekly_availability WHERE user_id = ?", (user_id,))
        for w in windows:
            cursor.execute("""
                INSERT INTO weekly_availability (user_id, weekday, start_time, end_time, max_session_min, is_active)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                user_id,
                w.get("weekday"),
                w.get("start_time"),
                w.get("end_time"),
                w.get("max_session_min"),
                1 if w.get("is_active", True) else 0,
            ))
        conn.commit()


def get_weekly_availability(user_id: int) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, user_id, weekday, start_time, end_time, max_session_min, is_active FROM weekly_availability WHERE user_id = ? ORDER BY weekday",
            (user_id,)
        )
        rows = cursor.fetchall()
        result = []
        for row in rows:
            d = dict(row)
            d["is_active"] = bool(d.get("is_active"))
            result.append(d)
        return result


def insert_training_session(
    user_id: int,
    date: str,
    activity_type: str,
    distance_km: Optional[float] = None,
    duration_min: Optional[float] = None,
    rpe: Optional[int] = None,
    avg_hr: Optional[int] = None,
    notes: Optional[str] = None,
    source: Optional[str] = None,
) -> int:
    now = dt.datetime.now().isoformat()
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO training_session (user_id, date, activity_type, distance_km, duration_min, rpe, avg_hr, notes, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, date, activity_type, distance_km, duration_min, rpe, avg_hr, notes, source or "manual", now))
        conn.commit()
        return _require_lastrowid(cursor)


def get_training_sessions(user_id: int, start_date: Optional[str] = None, end_date: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if start_date and end_date:
            cursor.execute("""
                SELECT id, user_id, date, activity_type, distance_km, duration_min, rpe, avg_hr, notes, source, created_at
                FROM training_session WHERE user_id = ? AND date >= ? AND date <= ? ORDER BY date
            """, (user_id, start_date, end_date))
        else:
            cursor.execute("""
                SELECT id, user_id, date, activity_type, distance_km, duration_min, rpe, avg_hr, notes, source, created_at
                FROM training_session WHERE user_id = ? ORDER BY date DESC
            """, (user_id,))
        return [dict(r) for r in cursor.fetchall()]


def insert_injury_status(
    user_id: int,
    start_date: str,
    injury_type: Optional[str] = None,
    severity: Optional[str] = None,
    allow_run: bool = False,
    rehab_goal: Optional[str] = None,
    notes: Optional[str] = None,
    end_date: Optional[str] = None,
) -> int:
    now = dt.datetime.now().isoformat()
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO injury_status (user_id, start_date, injury_type, severity, allow_run, rehab_goal, notes, end_date, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, start_date, injury_type, severity, 1 if allow_run else 0, rehab_goal, notes, end_date, now))
        conn.commit()
        return _require_lastrowid(cursor)


def get_injury_statuses(user_id: int, active_only: bool = True) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if active_only:
            cursor.execute("""
                SELECT id, user_id, start_date, injury_type, severity, allow_run, rehab_goal, notes, end_date, created_at
                FROM injury_status WHERE user_id = ? AND (end_date IS NULL OR end_date >= date('now')) ORDER BY start_date DESC
            """, (user_id,))
        else:
            cursor.execute("""
                SELECT id, user_id, start_date, injury_type, severity, allow_run, rehab_goal, notes, end_date, created_at
                FROM injury_status WHERE user_id = ? ORDER BY start_date DESC
            """, (user_id,))
        rows = cursor.fetchall()
        result = []
        for row in rows:
            d = dict(row)
            d["allow_run"] = bool(d.get("allow_run"))
            result.append(d)
        return result


def insert_plan_decision_log(
    user_id: int,
    plan_date: str,
    context_json: Dict[str, Any],
    rules_json: Optional[Dict[str, Any]] = None,
    explanation: Optional[str] = None,
) -> int:
    now = dt.datetime.now().isoformat()
    ctx_str = json.dumps(context_json, ensure_ascii=False)
    rules_str = json.dumps(rules_json, ensure_ascii=False) if rules_json else None
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO plan_decision_log (user_id, plan_date, context_json, rules_json, explanation, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, plan_date, ctx_str, rules_str, explanation, now))
        conn.commit()
        return _require_lastrowid(cursor)


# ========== Phase 0: Performance & Training Log CRUD ==========

def insert_performance(
    user_id: int,
    distance_km: float,
    time_seconds: int,
    performance_date: str,
    source: str = 'training',
    reliability: float = 1.0,
    avg_hr: Optional[int] = None,
    notes: Optional[str] = None
) -> int:
    """
    插入跑步成绩记录
    
    参数：
        user_id: 用户 ID
        distance_km: 距离（公里）
        time_seconds: 用时（秒）
        performance_date: 成绩日期（ISO 格式）
        source: 来源（race/training/test）
        reliability: 可信度（0-1，比赛=1.0，训练=0.8，估算=0.5）
        avg_hr: 平均心率（可选）
        notes: 备注
        
    返回：
        插入的记录 ID
    """
    now = dt.datetime.now().isoformat()
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO user_performances 
            (user_id, distance_km, time_seconds, performance_date, source, reliability, avg_hr, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, distance_km, time_seconds, performance_date, source, reliability, avg_hr, notes, now))
        conn.commit()
        return _require_lastrowid(cursor)


def get_recent_performances(user_id: int, limit: int = 10) -> List[Dict[str, Any]]:
    """
    获取用户最近的成绩记录
    
    参数：
        user_id: 用户 ID
        limit: 返回数量
        
    返回：
        成绩记录列表
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, user_id, distance_km, time_seconds, performance_date, 
                   source, reliability, avg_hr, notes, created_at
            FROM user_performances
            WHERE user_id = ?
            ORDER BY performance_date DESC, created_at DESC
            LIMIT ?
        """, (user_id, limit))
        
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def get_best_performance_by_distance(user_id: int, distance_km: float, tolerance: float = 0.5) -> Optional[Dict[str, Any]]:
    """
    获取用户在特定距离上的最佳成绩
    
    参数：
        user_id: 用户 ID
        distance_km: 目标距离
        tolerance: 距离容差（例如 0.5 表示 ±0.5km）
        
    返回：
        最佳成绩记录，如果不存在则返回 None
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, user_id, distance_km, time_seconds, performance_date,
                   source, reliability, avg_hr, notes, created_at
            FROM user_performances
            WHERE user_id = ?
              AND distance_km BETWEEN ? AND ?
            ORDER BY time_seconds ASC
            LIMIT 1
        """, (user_id, distance_km - tolerance, distance_km + tolerance))
        
        row = cursor.fetchone()
        return dict(row) if row else None


def insert_training_log(
    user_id: int,
    training_date: str,
    distance_km: float,
    duration_min: float,
    rpe: Optional[int] = None,
    avg_hr: Optional[int] = None,
    pain_score: int = 0,
    pain_area: Optional[str] = None,
    notes: Optional[str] = None,
    source: str = 'manual'
) -> int:
    """
    插入训练记录
    
    参数：
        user_id: 用户 ID
        training_date: 训练日期
        distance_km: 距离（公里）
        duration_min: 时长（分钟）
        rpe: 主观运动强度（1-10）
        avg_hr: 平均心率
        pain_score: 疼痛评分（0-10）
        pain_area: 疼痛部位
        notes: 备注
        source: 数据来源（manual/imported/device）
        
    返回：
        插入的记录 ID
        
    设计说明：
    - session_load: 内部负荷 = RPE × duration（Foster et al. 2001）
    - avg_pace_sec_per_km: 外部负荷指标（Impellizzeri et al. 2019）
    - intensity_category: 根据 RPE 粗分为 low(1-4)/moderate(5-6)/high(7-10)
    
    参考文献：
    Foster, C. et al. (2001). A new approach to monitoring exercise training.
    J Sports Sci, 19(11), 781-790.
    """
    now = dt.datetime.now().isoformat()
    
    # 计算派生字段
    avg_pace = duration_min * 60 / distance_km if distance_km > 0 else None
    session_load = float(rpe) * duration_min if rpe else None
    
    # 强度分类（基于 RPE）
    intensity_category = None
    if rpe:
        if rpe <= 4:
            intensity_category = 'low'
        elif rpe <= 6:
            intensity_category = 'moderate'
        else:
            intensity_category = 'high'
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO training_logs
            (user_id, training_date, distance_km, duration_min, avg_pace_sec_per_km,
             avg_hr, rpe, pain_score, pain_area, session_load, intensity_category, notes, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, training_date, distance_km, duration_min, avg_pace,
              avg_hr, rpe, pain_score, pain_area, session_load, intensity_category, notes, source, now))
        conn.commit()
        return _require_lastrowid(cursor)


def get_training_logs_range(user_id: int, start_date: str, end_date: str) -> List[Dict[str, Any]]:
    """
    获取指定日期范围的训练记录
    
    参数：
        user_id: 用户 ID
        start_date: 开始日期（ISO 格式）
        end_date: 结束日期（ISO 格式）
        
    返回：
        训练记录列表
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, user_id, training_date, distance_km, duration_min, avg_pace_sec_per_km,
                   avg_hr, rpe, pain_score, pain_area, session_load, intensity_category, notes, source, created_at
            FROM training_logs
            WHERE user_id = ?
              AND training_date BETWEEN ? AND ?
            ORDER BY training_date ASC
        """, (user_id, start_date, end_date))
        
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def get_weekly_training_logs(user_id: int, week_start_date: str) -> List[Dict[str, Any]]:
    """
    获取指定周的所有训练记录
    
    参数：
        user_id: 用户 ID
        week_start_date: 周开始日期（周一，ISO 格式）
        
    返回：
        训练记录列表
    """
    week_start = dt.date.fromisoformat(week_start_date)
    week_end = week_start + dt.timedelta(days=6)
    
    return get_training_logs_range(user_id, week_start.isoformat(), week_end.isoformat())


def get_capability_summary(user_id: int) -> Dict[str, Any]:
    """
    获取用户当前能力摘要（从最近成绩推算）
    
    返回：
        {
            "best_5k": {...},
            "best_10k": {...},
            "best_half_marathon": {...},
            "best_marathon": {...},
            "recent_performance": {...}
        }
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        summary = {}
        
        # 查找各距离最佳成绩
        distances = [
            ('best_5k', 5.0, 1.0),
            ('best_10k', 10.0, 1.0),
            ('best_half_marathon', 21.0975, 1.0),
            ('best_marathon', 42.195, 1.0)
        ]
        
        for key, distance, tolerance in distances:
            cursor.execute("""
                SELECT distance_km, time_seconds, performance_date, source
                FROM user_performances
                WHERE user_id = ?
                  AND distance_km BETWEEN ? AND ?
                ORDER BY time_seconds ASC
                LIMIT 1
            """, (user_id, distance - tolerance, distance + tolerance))
            
            row = cursor.fetchone()
            if row:
                summary[key] = {
                    'distance_km': row['distance_km'],
                    'time_seconds': row['time_seconds'],
                    'date': row['performance_date'],
                    'pace_per_km': row['time_seconds'] / row['distance_km']
                }
        
        # 最近一次成绩
        cursor.execute("""
            SELECT distance_km, time_seconds, performance_date, source
            FROM user_performances
            WHERE user_id = ?
            ORDER BY performance_date DESC, created_at DESC
            LIMIT 1
        """, (user_id,))
        
        row = cursor.fetchone()
        if row:
            summary['recent_performance'] = {
                'distance_km': row['distance_km'],
                'time_seconds': row['time_seconds'],
                'date': row['performance_date'],
                'source': row['source']
            }
        
        return summary

