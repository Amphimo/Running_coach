from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
import datetime as dt


def format_pace(min_per_km: float) -> str:
    """Format pace as M:SS/km string."""
    total_sec = int(round(min_per_km * 60))
    return f"{total_sec // 60}:{total_sec % 60:02d}/km"


class WorkoutType(Enum):
    EASY_RUN = "easy_run"
    AEROBIC_RUN = "aerobic_run"
    LSD = "lsd"
    RECOVERY_RUN = "recovery_run"
    TEMPO_RUN = "tempo_run"
    INTERVAL_RUN = "interval_run"
    FARTLEK = "fartlek"
    MARATHON_PACE = "marathon_pace"
    SPRINT = "sprint"
    CROSS_TRAINING = "cross_training"


WORKOUT_INTENSITY_MAP: Dict[WorkoutType, str] = {
    WorkoutType.EASY_RUN: "low",
    WorkoutType.AEROBIC_RUN: "low_moderate",
    WorkoutType.LSD: "low",
    WorkoutType.RECOVERY_RUN: "low",
    WorkoutType.CROSS_TRAINING: "low",
    WorkoutType.TEMPO_RUN: "moderate",
    WorkoutType.MARATHON_PACE: "moderate",
    WorkoutType.FARTLEK: "moderate",
    WorkoutType.INTERVAL_RUN: "high",
    WorkoutType.SPRINT: "high",
}

WORKOUT_DISPLAY_NAMES: Dict[str, str] = {
    WorkoutType.EASY_RUN.value: "轻松跑",
    WorkoutType.AEROBIC_RUN.value: "有氧跑",
    WorkoutType.LSD.value: "LSD",
    WorkoutType.RECOVERY_RUN.value: "恢复跑",
    WorkoutType.TEMPO_RUN.value: "节奏跑",
    WorkoutType.INTERVAL_RUN.value: "间歇跑",
    WorkoutType.FARTLEK.value: "法特莱克",
    WorkoutType.MARATHON_PACE.value: "马拉松配速跑",
    WorkoutType.SPRINT.value: "冲刺跑",
    WorkoutType.CROSS_TRAINING.value: "交叉训练",
    "easy": "轻松跑",
    "long": "LSD",
    "quality": "间歇跑",
    "threshold": "节奏跑",
    "interval": "间歇跑",
    "repetition": "冲刺跑",
    "long_run": "LSD",
    "recovery": "恢复跑",
    "strength": "交叉训练",
}

LEGACY_KIND_MAP: Dict[str, WorkoutType] = {
    "easy": WorkoutType.EASY_RUN,
    "long": WorkoutType.LSD,
    "quality": WorkoutType.INTERVAL_RUN,
    "threshold": WorkoutType.TEMPO_RUN,
    "interval": WorkoutType.INTERVAL_RUN,
    "repetition": WorkoutType.SPRINT,
    "long_run": WorkoutType.LSD,
    "recovery": WorkoutType.RECOVERY_RUN,
    "strength": WorkoutType.CROSS_TRAINING,
}

AUDIT_TYPE_MAP: Dict[str, str] = {
    WorkoutType.EASY_RUN.value: "easy",
    WorkoutType.AEROBIC_RUN.value: "easy",
    WorkoutType.LSD.value: "long_run",
    WorkoutType.RECOVERY_RUN.value: "easy",
    WorkoutType.TEMPO_RUN.value: "threshold",
    WorkoutType.INTERVAL_RUN.value: "interval",
    WorkoutType.FARTLEK.value: "interval",
    WorkoutType.MARATHON_PACE.value: "threshold",
    WorkoutType.SPRINT.value: "interval",
    WorkoutType.CROSS_TRAINING.value: "strength",
    "easy": "easy",
    "long": "long_run",
    "quality": "interval",
    "threshold": "threshold",
    "interval": "interval",
    "repetition": "interval",
    "long_run": "long_run",
    "recovery": "easy",
    "strength": "strength",
}


def normalize_workout_kind(kind: str) -> str:
    if not kind:
        return WorkoutType.EASY_RUN.value
    if kind in LEGACY_KIND_MAP:
        return LEGACY_KIND_MAP[kind].value
    try:
        return WorkoutType(kind).value
    except ValueError:
        return kind


def parse_workout_type(kind: str) -> Optional[WorkoutType]:
    if not kind:
        return None
    if kind in LEGACY_KIND_MAP:
        return LEGACY_KIND_MAP[kind]
    try:
        return WorkoutType(kind)
    except ValueError:
        return None


def _as_str(value: object, default: str = "") -> str:
    if isinstance(value, str):
        return value
    if value is None:
        return default
    return str(value)


def _as_optional_str(value: object) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return str(value)


def _as_optional_int(value: object) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        try:
            return int(float(s))
        except ValueError:
            return None
    return None


def _as_float(value: object, default: float = 0.0) -> float:
    if isinstance(value, bool):
        return float(int(value))
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return default
        try:
            return float(s)
        except ValueError:
            return default
    return default


def _as_list_of_dicts(value: object) -> List[Dict[str, object]]:
    if not isinstance(value, list):
        return []
    out: List[Dict[str, object]] = []
    for item in value:
        if isinstance(item, dict):
            out.append(item)
    return out


@dataclass(frozen=True)
class WorkoutTypeConfig:
    workout_type: WorkoutType
    target_hr_zones: str
    pace_factor: Optional[float]
    pace_reference: str
    duration_range_minutes: Tuple[int, int]
    warmup_min: int
    cooldown_min: int
    rpe_range: str
    purpose: str


DEFAULT_WORKOUT_CONFIGS: Dict[WorkoutType, WorkoutTypeConfig] = {
    WorkoutType.EASY_RUN: WorkoutTypeConfig(WorkoutType.EASY_RUN, "Z1-Z2", 0.8, "VDOT E配速 +20~40s/km", (25, 50), 8, 5, "3-4", "建立有氧基础"),
    WorkoutType.AEROBIC_RUN: WorkoutTypeConfig(WorkoutType.AEROBIC_RUN, "Z2", 0.5, "VDOT E配速 +10~30s/km", (35, 70), 8, 5, "3-4", "补充有氧支撑容量，改善轻松跑与长距离间的结构连续性"),
    WorkoutType.LSD: WorkoutTypeConfig(WorkoutType.LSD, "Z2", 0.7, "VDOT E配速 +10~30s/km", (40, 120), 10, 8, "3-4", "提升耐力与脂代谢"),
    WorkoutType.RECOVERY_RUN: WorkoutTypeConfig(WorkoutType.RECOVERY_RUN, "Z1", 1.2, "VDOT E配速 +40~60s/km", (15, 30), 5, 5, "2-3", "恢复与促进血流"),
    WorkoutType.TEMPO_RUN: WorkoutTypeConfig(WorkoutType.TEMPO_RUN, "Z4", -0.3, "VDOT T配速 +/-5s/km", (30, 55), 10, 8, "7", "提升乳酸阈值"),
    WorkoutType.INTERVAL_RUN: WorkoutTypeConfig(WorkoutType.INTERVAL_RUN, "Z4-Z5", -0.5, "VDOT I配速 +/-5s/km", (30, 55), 12, 8, "8-9", "提升VO2max与速度耐力"),
    WorkoutType.FARTLEK: WorkoutTypeConfig(WorkoutType.FARTLEK, "Z2-Z5", 0.2, "快段:VDOT I配速 / 慢段:VDOT E配速", (25, 45), 8, 5, "5-8", "用变速训练连接有氧与高强"),
    WorkoutType.MARATHON_PACE: WorkoutTypeConfig(WorkoutType.MARATHON_PACE, "Z3", -0.1, "VDOT M配速 +/-5s/km", (35, 70), 10, 8, "5-6", "建立比赛专项配速能力"),
    WorkoutType.SPRINT: WorkoutTypeConfig(WorkoutType.SPRINT, "Z5", -0.8, "VDOT R配速或更快", (25, 40), 10, 8, "9-10", "发展神经肌肉速度"),
    WorkoutType.CROSS_TRAINING: WorkoutTypeConfig(WorkoutType.CROSS_TRAINING, "N/A", None, "N/A", (30, 45), 5, 5, "4-5", "在降低冲击下补充负荷"),
}

@dataclass(frozen=True)
class GoalDistribution:
    goal_bucket: str
    needs_lsd: bool
    lsd_max_km: float
    weekly_core_slots: Dict[WorkoutType, int]
    rotation_pool: List[Tuple[WorkoutType, int]]
    low_intensity_target: float
    high_intensity_target: float


def get_goal_distribution(goal_distance_km: Optional[float]) -> GoalDistribution:
    if goal_distance_km is None:
        goal_distance_km = 10.0

    if goal_distance_km <= 5.5:
        return GoalDistribution(
            goal_bucket="5k",
            needs_lsd=False,
            lsd_max_km=12.0,
            weekly_core_slots={WorkoutType.INTERVAL_RUN: 1, WorkoutType.TEMPO_RUN: 1},
            rotation_pool=[
                (WorkoutType.FARTLEK, 2),
                (WorkoutType.SPRINT, 3),
                (WorkoutType.CROSS_TRAINING, 4),
            ],
            low_intensity_target=0.70,
            high_intensity_target=0.30,
        )

    if goal_distance_km <= 11.0:
        return GoalDistribution(
            goal_bucket="10k",
            needs_lsd=True,
            lsd_max_km=16.0,
            weekly_core_slots={WorkoutType.INTERVAL_RUN: 1, WorkoutType.TEMPO_RUN: 1},
            rotation_pool=[
                (WorkoutType.FARTLEK, 2),
                (WorkoutType.MARATHON_PACE, 3),
                (WorkoutType.CROSS_TRAINING, 4),
            ],
            low_intensity_target=0.75,
            high_intensity_target=0.25,
        )

    if goal_distance_km <= 22.0:
        return GoalDistribution(
            goal_bucket="hm",
            needs_lsd=True,
            lsd_max_km=22.0,
            weekly_core_slots={WorkoutType.TEMPO_RUN: 1, WorkoutType.LSD: 1},
            rotation_pool=[
                (WorkoutType.INTERVAL_RUN, 2),
                (WorkoutType.MARATHON_PACE, 2),
                (WorkoutType.FARTLEK, 3),
                (WorkoutType.CROSS_TRAINING, 4),
            ],
            low_intensity_target=0.80,
            high_intensity_target=0.20,
        )

    return GoalDistribution(
        goal_bucket="fm",
        needs_lsd=True,
        lsd_max_km=35.0,
        weekly_core_slots={WorkoutType.MARATHON_PACE: 1, WorkoutType.LSD: 1},
        rotation_pool=[
            (WorkoutType.TEMPO_RUN, 2),
            (WorkoutType.FARTLEK, 3),
            (WorkoutType.RECOVERY_RUN, 2),
            (WorkoutType.CROSS_TRAINING, 4),
        ],
        low_intensity_target=0.85,
        high_intensity_target=0.15,
    )


@dataclass
class Goal:
    # goal_type: "weekly_km" | "distance_event" | "time_5k" | "time_event"
    goal_type: str
    target_value: float
    unit: str               # "km/week" | "km" | "sec"
    deadline_weeks: int
    note: str = ""
    target_distance_km: Optional[float] = None
    performance_focus: Optional[bool] = None


@dataclass
class WearableHR:
    hr_max: Optional[int] = None
    hr_rest: Optional[int] = None
    hr_lthr: Optional[int] = None  # lactate threshold HR


@dataclass
class Preferences:
    weekly_days: int = 4
    long_run_day: str = "Sun"
    dislike_long_intervals: bool = False
    preferred_interval_seconds: int = 15
    injury_risk: str = "normal"  # low/normal/high
    max_minutes_per_session: int = 50


@dataclass
class UserProfile:
    name: str
    current_weekly_km: float
    longest_run_km: float
    current_5k_time_sec: Optional[int] = None
    preferences: Preferences = field(default_factory=Preferences)
    goal: Goal = field(default_factory=lambda: Goal("weekly_km", 20, "km/week", 8))
    wearable_hr: WearableHR = field(default_factory=WearableHR)


@dataclass
class HRZones:
    z1: Optional[Tuple[int, int]] = None
    z2: Optional[Tuple[int, int]] = None
    z3: Optional[Tuple[int, int]] = None
    z4: Optional[Tuple[int, int]] = None
    z5: Optional[Tuple[int, int]] = None
    method: str = "none"  # lthr/hrr/hrmax/none


@dataclass
class Segment:
    title: str                 # "热身" / "主训练" / "放松" / "重复"
    minutes: Optional[int] = None
    reps: Optional[int] = None
    work_sec: Optional[int] = None
    rest_sec: Optional[int] = None
    zone: Optional[str] = None
    hr: Optional[str] = None
    note: str = ""

    def to_dict(self) -> Dict[str, object]:
        return {
            "title": self.title,
            "minutes": self.minutes,
            "reps": self.reps,
            "work_sec": self.work_sec,
            "rest_sec": self.rest_sec,
            "zone": self.zone,
            "hr": self.hr,
            "note": self.note,
        }

    @staticmethod
    def from_dict(d: Dict[str, object]) -> "Segment":
        return Segment(
            title=_as_str(d.get("title"), ""),
            minutes=_as_optional_int(d.get("minutes")),
            reps=_as_optional_int(d.get("reps")),
            work_sec=_as_optional_int(d.get("work_sec")),
            rest_sec=_as_optional_int(d.get("rest_sec")),
            zone=_as_optional_str(d.get("zone")),
            hr=_as_optional_str(d.get("hr")),
            note=_as_str(d.get("note"), ""),
        )


@dataclass
class Workout:
    date: dt.date
    kind: str
    planned_km: float
    planned_minutes: int
    summary: str                           # 一句话总结（用于日历紧凑显示）
    segments: List[Segment] = field(default_factory=list)
    workout_id: Optional[str] = None       # 唯一标识符，用于与训练日志关联
    intensity_hint: Optional[str] = None   # 强度提示（RPE区间等）
    warmup_minutes: int = 0                # 热身时长
    main_minutes: int = 0                  # 主跑时长（实际跑步时间）
    cooldown_minutes: int = 0              # 放松时长
    target_pace_min_per_km: Optional[float] = None  # 目标配速（min/km）

    def __post_init__(self) -> None:
        self.kind = normalize_workout_kind(self.kind)
        # 如果未设置分段时长，根据总时长作为默认
        if self.main_minutes == 0 and self.planned_minutes > 0:
            if self.segments:
                for seg in self.segments:
                    if "主" in seg.title and seg.minutes:
                        self.main_minutes = seg.minutes
                        break
            if self.main_minutes == 0:
                self.main_minutes = self.planned_minutes

    def to_dict(self) -> Dict[str, object]:
        result: Dict[str, object] = {
            "date": self.date.isoformat(),
            "kind": self.kind,
            "planned_km": float(self.planned_km),
            "planned_minutes": int(self.planned_minutes),
            "summary": self.summary,
            "segments": [s.to_dict() for s in self.segments],
            "warmup_minutes": int(self.warmup_minutes),
            "main_minutes": int(self.main_minutes),
            "cooldown_minutes": int(self.cooldown_minutes),
        }
        if self.target_pace_min_per_km is not None:
            result["target_pace_min_per_km"] = round(self.target_pace_min_per_km, 2)
        if self.workout_id is not None:
            result["workout_id"] = self.workout_id
        if self.intensity_hint is not None:
            result["intensity_hint"] = self.intensity_hint
        return result

    @staticmethod
    def from_dict(d: Dict[str, object]) -> "Workout":
        raw_date = _as_str(d.get("date"), dt.date.today().isoformat())
        return Workout(
            date=dt.date.fromisoformat(raw_date),
            kind=normalize_workout_kind(_as_str(d.get("kind"), "easy_run")),
            planned_km=_as_float(d.get("planned_km"), 0.0),
            planned_minutes=int(_as_float(d.get("planned_minutes"), 0.0)),
            summary=_as_str(d.get("summary"), ""),
            segments=[Segment.from_dict(x) for x in _as_list_of_dicts(d.get("segments"))],
            workout_id=_as_optional_str(d.get("workout_id")),
            intensity_hint=_as_optional_str(d.get("intensity_hint")),
            warmup_minutes=int(_as_float(d.get("warmup_minutes"), 0.0)),
            main_minutes=int(_as_float(d.get("main_minutes"), 0.0)),
            cooldown_minutes=int(_as_float(d.get("cooldown_minutes"), 0.0)),
            target_pace_min_per_km=_as_float(d.get("target_pace_min_per_km"), 0.0) or None,
        )

    @property
    def workout_type(self) -> Optional[WorkoutType]:
        return parse_workout_type(self.kind)

    @property
    def intensity_category(self) -> Optional[str]:
        workout_type = self.workout_type
        if workout_type is None:
            return None
        return WORKOUT_INTENSITY_MAP.get(workout_type)
    
    @property
    def actual_pace_min_per_km(self) -> float:
        """实际主跑配速（仅基于主跑时长）"""
        if self.planned_km <= 0 or self.main_minutes <= 0:
            return 0.0
        return self.main_minutes / self.planned_km

    @property
    def pace_display(self) -> str:
        if self.target_pace_min_per_km is None:
            return ""
        return format_pace(self.target_pace_min_per_km)

    @property
    def actual_pace_formatted(self) -> str:
        """格式化的主跑配速（分:秒/km）"""
        pace_min_per_km = self.actual_pace_min_per_km
        if pace_min_per_km <= 0:
            return "N/A"
        return format_pace(pace_min_per_km)


@dataclass
class TrainingPlan:
    start_date: dt.date
    weeks: int
    workouts: List[Workout] = field(default_factory=list)

    def calculate_acwr(self) -> Dict[str, float]:
        """计算ACWR（急性/慢性负荷比）"""
        if self.weeks < 4:
            return {"acwr": 0.0, "acute": 0.0, "chronic": 0.0}

        weekly_volumes: List[float] = []
        for wk in range(self.weeks):
            week_start = self.start_date + dt.timedelta(days=wk * 7)
            week_end = week_start + dt.timedelta(days=6)
            volume = sum(w.planned_km for w in self.workouts if week_start <= w.date <= week_end)
            weekly_volumes.append(volume)

        acute_load = weekly_volumes[-1] if weekly_volumes else 0.0
        chronic_load = sum(weekly_volumes[-4:]) / 4.0 if len(weekly_volumes) >= 4 else 0.0

        acwr = (acute_load / chronic_load) if chronic_load > 0 else 0.0
        return {"acwr": acwr, "acute": acute_load, "chronic": chronic_load}

    def to_dict(self) -> Dict[str, object]:
        return {
            "start_date": self.start_date.isoformat(),
            "weeks": int(self.weeks),
            "workouts": [w.to_dict() for w in self.workouts],
        }

    @staticmethod
    def from_dict(d: Dict[str, object]) -> "TrainingPlan":
        raw_start = _as_str(d.get("start_date"), dt.date.today().isoformat())
        return TrainingPlan(
            start_date=dt.date.fromisoformat(raw_start),
            weeks=int(_as_float(d.get("weeks"), 0.0)),
            workouts=[Workout.from_dict(x) for x in _as_list_of_dicts(d.get("workouts"))],
        )

    def get_training_stats(self) -> Dict[str, object]:
        """返回训练统计信息：每周公里、每周分钟、总公里、总分钟和平均周跑量。"""
        weekly_km: List[float] = []
        weekly_minutes: List[int] = []
        for wk in range(self.weeks):
            week_start = self.start_date + dt.timedelta(days=wk * 7)
            week_end = week_start + dt.timedelta(days=6)
            km = sum(w.planned_km for w in self.workouts if week_start <= w.date <= week_end)
            mins = sum(w.planned_minutes for w in self.workouts if week_start <= w.date <= week_end)
            weekly_km.append(km)
            weekly_minutes.append(mins)

        total_km = sum(weekly_km)
        total_minutes = sum(weekly_minutes)
        avg_weekly = total_km / self.weeks if self.weeks else 0.0

        return {
            "start_date": self.start_date,
            "weeks": self.weeks,
            "weekly_km": weekly_km,
            "weekly_minutes": weekly_minutes,
            "total_km": total_km,
            "total_minutes": total_minutes,
            "avg_weekly_km": avg_weekly,
        }

    def generate_progress_chart(self) -> Dict[str, object]:
        """生成用于前端展示的进度数据（标签 + 每周公里数）。"""
        stats = self.get_training_stats()
        labels = [f"W{idx + 1}" for idx in range(self.weeks)]
        return {
            "labels": labels,
            "weekly_km": stats.get("weekly_km", []),
            "total_km": stats.get("total_km", 0.0),
        }
