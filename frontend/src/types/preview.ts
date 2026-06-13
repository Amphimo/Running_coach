export interface PreviewOverview {
  plan_style: string;
  weekly_structure: string;
  peak_weekly_km: number;
  peak_long_run_km: number;
  training_density: string;
  coaching_focus: string;
}

export interface PreviewGoal {
  strategy_name: string;
  goal_family: string;
  performance_focus: boolean;
}

export interface PreviewReadiness {
  feasible: boolean;
  risk_level: string;
  review_score: number;
}

export interface PreviewWeek {
  week_number: number;
  target_weekly_km: number;
  longest_run_km: number;
  quality_sessions: string[];
  workout_types: string[];
  summary: string;
}

export interface PreviewMeta {
  schema_version: string;
  generated_by: string;
}

export interface PreviewResponse {
  status: string;
  overview: PreviewOverview;
  goal: PreviewGoal;
  readiness: PreviewReadiness;
  messages: string[];
  warnings: string[];
  weeks: PreviewWeek[];
  meta: PreviewMeta;
}

export interface GateIssue {
  code: string;
  severity: "blocking" | "warning" | string;
  message: string;
  fields: string[];
  details: Record<string, unknown>;
}

export interface GateReview {
  status: "OK" | "NEEDS_CONFIRMATION" | "NOT_FEASIBLE" | string;
  blocking_issues: GateIssue[];
  warning_issues: GateIssue[];
}

export interface PreferencesPayload {
  weekly_days: number;
  long_run_day: string;
  injury_risk: string;
  max_minutes_per_session: number;
  dislike_long_intervals: boolean;
  preferred_interval_seconds: number;
}

export interface GoalPayload {
  goal_type: string;
  target_value: number;
  unit: string;
  deadline_weeks: number;
  target_distance_km: number | null;
  note: string;
  performance_focus: boolean | null;
}

export interface WearableHrPayload {
  hr_max: number | null;
  hr_rest: number | null;
  hr_lthr: number | null;
}

export interface RunnerProfilePayload {
  name: string;
  current_weekly_km: number;
  longest_run_km: number;
  current_5k_time_sec: number | null;
  preferences: PreferencesPayload;
  goal: GoalPayload;
  wearable_hr: WearableHrPayload;
}

export interface PreviewRequest {
  profile: RunnerProfilePayload;
  weeks: number;
  force?: boolean;
}
