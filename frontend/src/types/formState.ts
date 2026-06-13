export interface PreviewFormState {
  name: string;
  current_weekly_km: number;
  longest_run_km: number;

  recent_run_distance_km: number | null;
  recent_run_hours: number;
  recent_run_minutes: number;
  recent_run_seconds: number;

  weekly_days: number;
  long_run_day: string;
  injury_risk: string;
  max_minutes_per_session: number;
  dislike_long_intervals: boolean;
  preferred_interval_seconds: number;

  goal_type: "distance_event" | "time_event" | "weekly_km";
  goal_distance_km: number;
  goal_time_distance_km: number;
  goal_time_hours: number;
  goal_time_minutes: number;
  goal_time_seconds: number;
  goal_weekly_km: number;
  deadline_weeks: number;
  performance_focus: boolean | null;

  hr_max: number | null;
  hr_rest: number | null;
  hr_lthr: number | null;

  preview_weeks: number;
}
