<template>
  <main class="app-layout">
    <header class="app-header">
      <div class="header-inner">
        <div class="brand">
          <span class="brand-icon">R</span>
          <div>
            <h1 class="brand-title">Running Couch</h1>
            <p class="brand-sub">Preview a training plan</p>
          </div>
        </div>
      </div>
    </header>

    <div class="two-col">
      <!-- Left: Form Panel -->
      <aside class="form-panel">
        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
          @submit.prevent
        >
          <section class="form-section">
            <RunnerProfileForm :form="form" :highlighted-fields="highlightedFields" />
          </section>

          <section class="form-section">
            <GoalForm :form="form" :highlighted-fields="highlightedFields" />
          </section>

          <section class="form-section">
            <TrainingPreferencesForm :form="form" />
          </section>

          <section class="form-section">
            <HeartRateForm :form="form" />
          </section>

          <section class="form-section form-section--last">
            <PreviewSettingsForm :form="form" />
          </section>

          <el-button
            type="primary"
            :loading="loading"
            class="btn-generate"
            @click="submitPreview"
          >
            {{ loading ? 'Generating…' : 'Generate Preview' }}
          </el-button>
          <p class="disclaimer">Preview plans are advisory drafts only. Final training decisions should consider real-world readiness and recovery.</p>

          <el-alert
            v-if="error"
            class="error-alert"
            :title="error"
            type="error"
            show-icon
            :closable="false"
          />

          <el-card v-if="reviewMessages.length" class="review-card" shadow="never">
            <h3>Goal Review</h3>
            <ul>
              <li v-for="message in reviewMessages" :key="message">{{ message }}</li>
            </ul>
          </el-card>
        </el-form>
      </aside>

      <!-- Right: Results Panel -->
      <section class="results-panel">
        <template v-if="loading">
          <div class="loading-state">
            <div class="loading-card">
              <div class="loading-spinner" />
              <p>Generating preview…</p>
            </div>
          </div>
        </template>

        <template v-else-if="preview">
          <PlanOverviewCard
            :overview="preview.overview"
            :status="preview.status"
            :review-score="preview.readiness.review_score"
          />

          <el-card class="messages-card" shadow="never">
            <h2 class="section-heading">Key Messages</h2>
            <ul class="message-list">
              <li v-for="message in preview.messages" :key="message">{{ message }}</li>
            </ul>
          </el-card>

          <WeeklyPreviewList :weeks="preview.weeks" />
          <WarningPanel :warnings="preview.warnings" />
        </template>

        <div v-else class="empty-state">
          <div class="empty-card">
            <div class="empty-icon">
              <svg viewBox="0 0 48 48" fill="none" width="48" height="48">
                <rect x="6" y="10" width="36" height="28" rx="4" stroke="#bccdb4" stroke-width="2" fill="none"/>
                <line x1="16" y1="20" x2="32" y2="20" stroke="#bccdb4" stroke-width="2" stroke-linecap="round"/>
                <line x1="16" y1="26" x2="28" y2="26" stroke="#bccdb4" stroke-width="2" stroke-linecap="round"/>
                <line x1="16" y1="32" x2="24" y2="32" stroke="#bccdb4" stroke-width="2" stroke-linecap="round"/>
              </svg>
            </div>
            <h3>No preview yet</h3>
            <p>Fill in your runner profile and goals, then click <strong>Generate Preview</strong> to see your training plan.</p>
          </div>
        </div>
      </section>
    </div>
  </main>
</template>

<script setup lang="ts">
import { reactive, ref, watch } from "vue";
import { ElMessageBox, type FormInstance, type FormRules } from "element-plus";
import { generatePreview, PreviewGateError } from "../api/previewApi";
import PlanOverviewCard from "../components/PlanOverviewCard.vue";
import WeeklyPreviewList from "../components/WeeklyPreviewList.vue";
import WarningPanel from "../components/WarningPanel.vue";
import RunnerProfileForm from "../components/forms/RunnerProfileForm.vue";
import GoalForm from "../components/forms/GoalForm.vue";
import TrainingPreferencesForm from "../components/forms/TrainingPreferencesForm.vue";
import HeartRateForm from "../components/forms/HeartRateForm.vue";
import PreviewSettingsForm from "../components/forms/PreviewSettingsForm.vue";
import type { GoalPayload, PreviewRequest, PreviewResponse } from "../types/preview";
import type { PreviewFormState } from "../types/formState";

const loading = ref(false);
const error = ref("");
const preview = ref<PreviewResponse | null>(null);
const formRef = ref<FormInstance>();
const highlightedFields = ref(new Set<string>());
const reviewMessages = ref<string[]>([]);

const form = reactive<PreviewFormState>({
  name: "Test Runner",
  current_weekly_km: 30,
  longest_run_km: 10,

  recent_run_distance_km: null,
  recent_run_hours: 0,
  recent_run_minutes: 0,
  recent_run_seconds: 0,

  weekly_days: 5,
  long_run_day: "Sun",
  injury_risk: "normal",
  max_minutes_per_session: 70,
  dislike_long_intervals: false,
  preferred_interval_seconds: 15,

  goal_type: "distance_event",
  goal_distance_km: 10,
  goal_time_distance_km: 10,
  goal_time_hours: 0,
  goal_time_minutes: 50,
  goal_time_seconds: 0,
  goal_weekly_km: 30,
  deadline_weeks: 8,
  performance_focus: true,

  hr_max: null,
  hr_rest: null,
  hr_lthr: null,

  preview_weeks: 8,
});

// Reset performance_focus when goal type changes
watch(() => form.goal_type, (newType) => {
  if (newType === "weekly_km") {
    form.performance_focus = false;
  } else {
    form.performance_focus = true;
  }
});

const rules = reactive<FormRules<PreviewFormState>>({
  name: [{ required: true, message: "Name is required", trigger: "blur" }],
  current_weekly_km: [
    { required: true, message: "Required", trigger: "change" },
    { type: "number", min: 0, message: "Must be >= 0", trigger: "change" },
  ],
  longest_run_km: [
    { required: true, message: "Required", trigger: "change" },
    { type: "number", min: 0, message: "Must be >= 0", trigger: "change" },
  ],
  weekly_days: [
    { type: "number", min: 2, max: 7, message: "Must be 2-7", trigger: "change" },
  ],
  deadline_weeks: [
    { type: "number", min: 1, message: "Must be >= 1", trigger: "change" },
  ],
  preview_weeks: [
    { type: "number", min: 1, message: "Must be >= 1", trigger: "change" },
  ],
  goal_distance_km: [
    { type: "number", min: 1, message: "Must be > 0", trigger: "change" },
  ],
  goal_time_distance_km: [
    { type: "number", min: 1, message: "Must be > 0", trigger: "change" },
  ],
  goal_weekly_km: [
    { type: "number", min: 1, message: "Must be > 0", trigger: "change" },
  ],
  recent_run_distance_km: [
    {
      validator: (_rule, value: number | null, callback) => {
        if (value === null || value === undefined || value === 0) {
          callback();
          return;
        }
        if (value < 0.5) {
          callback(new Error("Must be >= 0.5 km"));
          return;
        }
        if (value > 100) {
          callback(new Error("Must be <= 100 km"));
          return;
        }
        callback();
      },
      trigger: "change",
    },
  ],
});

async function submitPreview(): Promise<void> {
  if (!formRef.value) return;
  const valid = await formRef.value.validate().catch(() => false);
  if (!valid) return;

  // Cross-field validation: recent run distance vs time consistency
  const hasDist = (form.recent_run_distance_km ?? 0) > 0;
  const totalRunSec =
    (form.recent_run_hours || 0) * 3600 +
    (form.recent_run_minutes || 0) * 60 +
    (form.recent_run_seconds || 0);
  const hasTime = totalRunSec > 0;

  if (hasDist && !hasTime) {
    error.value = "Recent run time must be set when distance is provided.";
    return;
  }
  if (hasTime && !hasDist) {
    error.value = "Recent run distance must be set when time is provided.";
    return;
  }
  if (hasTime && totalRunSec < 300) {
    error.value = "Recent run time must be at least 5 minutes.";
    return;
  }
  if (hasTime && totalRunSec > 86400) {
    error.value = "Recent run time must be under 24 hours.";
    return;
  }

  // Additional validation for time_event: total time must be > 0
  if (form.goal_type === "time_event") {
    const totalSec =
      (form.goal_time_hours || 0) * 3600 +
      (form.goal_time_minutes || 0) * 60 +
      (form.goal_time_seconds || 0);
    if (totalSec <= 0) {
      error.value = "Target time must be greater than zero.";
      return;
    }
  }

  loading.value = true;
  error.value = "";
  reviewMessages.value = [];
  highlightedFields.value = new Set();

  try {
    preview.value = await generatePreview(buildPayload(false));
  } catch (err) {
    if (err instanceof PreviewGateError) {
      await handleGateError(err);
    } else {
      error.value = err instanceof Error ? err.message : "Unable to generate preview.";
    }
  } finally {
    loading.value = false;
  }
}

async function handleGateError(err: PreviewGateError): Promise<void> {
  const review = err.review;
  const issues = [
    ...(review?.blocking_issues || []),
    ...(review?.warning_issues || []),
  ];
  reviewMessages.value = issues.map((issue) => issue.message);
  highlightedFields.value = new Set(issues.flatMap((issue) => issue.fields || []));

  if (err.code === "NOT_FEASIBLE") {
    error.value = "当前目标与基础能力不匹配，请修改高亮字段后再生成预览。";
    return;
  }

  if (err.code !== "NEEDS_CONFIRMATION") {
    error.value = err.message;
    return;
  }

  try {
    await ElMessageBox.confirm(
      reviewMessages.value.join("\n\n"),
      "目标配速风险较高",
      {
        confirmButtonText: "继续生成高风险预览",
        cancelButtonText: "返回修改",
        type: "warning",
      },
    );
  } catch {
    error.value = "目标配速风险较高，建议调整为更现实的成绩。";
    return;
  }

  loading.value = true;
  error.value = "";
  try {
    preview.value = await generatePreview(buildPayload(true));
  } catch (forceErr) {
    error.value = forceErr instanceof Error ? forceErr.message : "Unable to generate high-risk preview.";
  }
}

function buildGoal(): GoalPayload {
  if (form.goal_type === "time_event") {
    const totalSeconds =
      (form.goal_time_hours || 0) * 3600 +
      (form.goal_time_minutes || 0) * 60 +
      (form.goal_time_seconds || 0);
    return {
      goal_type: "time_event",
      target_value: totalSeconds,
      unit: "sec",
      deadline_weeks: Number(form.deadline_weeks),
      target_distance_km: Number(form.goal_time_distance_km),
      note: `${form.goal_time_distance_km}K target ${form.goal_time_hours}:${String(form.goal_time_minutes).padStart(2, "0")}:${String(form.goal_time_seconds).padStart(2, "0")} from Vue`,
      performance_focus: form.performance_focus,
    };
  }

  if (form.goal_type === "weekly_km") {
    return {
      goal_type: "weekly_km",
      target_value: Number(form.goal_weekly_km),
      unit: "km/week",
      deadline_weeks: Number(form.deadline_weeks),
      target_distance_km: null,
      note: `Weekly ${form.goal_weekly_km}km target from Vue`,
      performance_focus: form.performance_focus,
    };
  }

  // distance_event (default)
  const dist = Number(form.goal_distance_km);
  return {
    goal_type: "distance_event",
    target_value: dist,
    unit: "km",
    deadline_weeks: Number(form.deadline_weeks),
    target_distance_km: dist,
    note: `${dist}K preview from Vue`,
    performance_focus: form.performance_focus,
  };
}

function estimate5kTime(): number | null {
  const dist = form.recent_run_distance_km;
  const totalSec =
    (form.recent_run_hours || 0) * 3600 +
    (form.recent_run_minutes || 0) * 60 +
    (form.recent_run_seconds || 0);

  if (!dist || dist <= 0 || totalSec <= 0) {
    return null;
  }
  // Riegel formula: T2 = T1 * (D2/D1)^1.06
  const estimated = totalSec * Math.pow(5 / dist, 1.06);
  return Math.round(estimated);
}

function buildPayload(force = false): PreviewRequest {
  const estimated5k = estimate5kTime();
  return {
    profile: {
      name: form.name,
      current_weekly_km: Number(form.current_weekly_km),
      longest_run_km: Number(form.longest_run_km),
      current_5k_time_sec: estimated5k,
      preferences: {
        weekly_days: Number(form.weekly_days),
        long_run_day: form.long_run_day,
        injury_risk: form.injury_risk,
        max_minutes_per_session: Number(form.max_minutes_per_session),
        dislike_long_intervals: form.dislike_long_intervals,
        preferred_interval_seconds: Number(form.preferred_interval_seconds),
      },
      goal: buildGoal(),
      wearable_hr: {
        hr_max: optionalNumber(form.hr_max),
        hr_rest: optionalNumber(form.hr_rest),
        hr_lthr: optionalNumber(form.hr_lthr),
      },
    },
    weeks: Number(form.preview_weeks),
    force,
  };
}

function optionalNumber(value: number | null): number | null {
  if (value === null || value === undefined) {
    return null;
  }
  return Number.isFinite(value) ? Number(value) : null;
}
</script>

<style scoped>
/* ===== Global Layout ===== */
.app-layout {
  min-height: 100vh;
  background: #f4f7f2;
  font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  color: #1a2a16;
}

.app-header {
  background: #ffffff;
  border-bottom: 1px solid #e2ece0;
}

.header-inner {
  max-width: 1200px;
  margin: 0 auto;
  padding: 16px 32px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 14px;
}

.brand-icon {
  width: 40px;
  height: 40px;
  background: #3b7a33;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: white;
  font-size: 18px;
  font-weight: 700;
  font-family: ui-sans-serif, system-ui, sans-serif;
  flex-shrink: 0;
}

.brand-title {
  font-size: 20px;
  font-weight: 700;
  color: #1a2a16;
  letter-spacing: -0.02em;
  margin: 0;
  line-height: 1.2;
}

.brand-sub {
  margin: 0;
  font-size: 13px;
  color: #7a9272;
}

/* ===== Two Column Layout ===== */
.two-col {
  max-width: 1200px;
  margin: 0 auto;
  padding: 28px 32px 48px;
  display: grid;
  grid-template-columns: 380px minmax(0, 1fr);
  gap: 28px;
  align-items: start;
}

/* ===== Form Panel ===== */
.form-panel {
  position: sticky;
  top: 20px;
}

.form-section {
  background: #ffffff;
  border: 1px solid #e2ece0;
  border-radius: 14px;
  padding: 18px 20px 14px;
  margin-bottom: 14px;
  transition: box-shadow 0.2s;
}

.form-section--last {
  margin-bottom: 0;
}

.form-panel :deep(.el-form-item) {
  margin-bottom: 14px;
}

.form-panel :deep(.el-form-item__label) {
  font-size: 12.5px;
  font-weight: 600;
  color: #3a5234;
  padding-bottom: 4px;
  line-height: 1.4;
}

.form-panel :deep(.el-input-number) {
  width: 100%;
}

.form-panel :deep(.el-select) {
  width: 100%;
}

.form-panel :deep(.el-form-item--small) {
  margin-bottom: 12px;
}

.btn-generate {
  width: 100%;
  margin-top: 18px;
  height: 44px;
  font-size: 15px;
  font-weight: 600;
  border-radius: 10px;
  --el-button-bg-color: #3b7a33;
  --el-button-border-color: #3b7a33;
  --el-button-hover-bg-color: #2f6628;
  --el-button-hover-border-color: #2f6628;
  --el-button-active-bg-color: #265521;
  --el-button-active-border-color: #265521;
}

.btn-generate:hover {
  box-shadow: 0 4px 12px rgba(59, 122, 51, 0.3);
}

.disclaimer {
  margin: 10px 0 0;
  font-size: 11.5px;
  color: #98ae90;
  text-align: center;
  line-height: 1.5;
}

.error-alert {
  margin-top: 14px;
}

.review-card {
  margin-top: 14px;
  border-color: #f3c36b;
  background: #fff8e7;
  border-radius: 12px;
}

.review-card h3 {
  margin: 0 0 8px;
  font-size: 14px;
  color: #7a4a00;
}

.review-card ul {
  margin: 0;
  padding-left: 18px;
  color: #6b4b12;
  font-size: 13px;
}

:deep(.review-field .el-input__wrapper),
:deep(.review-field .el-select__wrapper) {
  box-shadow: 0 0 0 1px #d97706 inset;
  background: #fff8e7;
}

/* ===== Results Panel ===== */
.results-panel {
  display: grid;
  gap: 20px;
}

/* === Key Messages === */
.messages-card {
  border-radius: 14px;
  border: 1px solid #e2ece0;
}

.section-heading {
  font-size: 16px;
  font-weight: 700;
  color: #1a2a16;
  margin: 0 0 12px;
}

.message-list {
  margin: 0;
  padding-left: 20px;
  color: #42513c;
  font-size: 14px;
  line-height: 1.6;
}

.message-list li + li {
  margin-top: 6px;
}

/* ===== Loading State ===== */
.loading-state {
  display: flex;
  justify-content: center;
  padding-top: 60px;
}

.loading-card {
  text-align: center;
  color: #5a7352;
}

.loading-spinner {
  width: 36px;
  height: 36px;
  margin: 0 auto 16px;
  border: 3px solid #dde8d8;
  border-top-color: #3b7a33;
  border-radius: 50%;
  animation: spin 0.7s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.loading-card p {
  margin: 0;
  font-size: 14px;
}

/* ===== Empty State ===== */
.empty-state {
  display: flex;
  justify-content: center;
  padding-top: 60px;
}

.empty-card {
  text-align: center;
  max-width: 340px;
}

.empty-icon {
  margin-bottom: 20px;
  opacity: 0.5;
}

.empty-card h3 {
  font-size: 18px;
  font-weight: 700;
  color: #1a2a16;
  margin: 0 0 8px;
}

.empty-card p {
  margin: 0;
  color: #6d8865;
  font-size: 14px;
  line-height: 1.6;
}

/* ===== Responsive ===== */
@media (max-width: 900px) {
  .two-col {
    grid-template-columns: 1fr;
    padding: 20px 16px 40px;
    gap: 20px;
  }

  .form-panel {
    position: static;
  }

  .header-inner {
    flex-direction: column;
    align-items: flex-start;
    padding: 14px 20px;
  }
}
</style>
