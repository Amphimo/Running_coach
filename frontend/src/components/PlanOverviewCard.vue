<template>
  <el-card class="overview-card" shadow="never">
    <div class="overview-top">
      <div>
        <div class="status-badge" :class="statusClass">
          <span class="status-dot" />
          {{ statusLabel }}
        </div>
        <h2 class="plan-title">{{ overview.plan_style }}</h2>
        <p class="plan-structure">{{ overview.weekly_structure }}</p>
      </div>
      <div class="score-badge" :class="scoreLevel">
        <span class="score-value">{{ reviewScore.toFixed(1) }}</span>
        <span class="score-label">Review Score</span>
      </div>
    </div>

    <el-alert
      v-if="status === 'NOT_READY'"
      class="not-ready-alert"
      title="This draft is NOT READY for execution."
      description="The provided inputs appear incomplete, unrealistic, or inconsistent. Treat this preview as informational only."
      type="error"
      :closable="false"
      show-icon
    />

    <div class="metric-grid">
      <div class="metric-card">
        <span class="metric-label">Training Density</span>
        <span class="metric-value">{{ overview.training_density }}</span>
      </div>
      <div class="metric-card">
        <span class="metric-label">Coaching Focus</span>
        <span class="metric-value">{{ overview.coaching_focus }}</span>
      </div>
      <div class="metric-card">
        <span class="metric-label">Peak Weekly Volume</span>
        <span class="metric-value">{{ overview.peak_weekly_km.toFixed(1) }} <span class="metric-unit">km</span></span>
      </div>
      <div class="metric-card">
        <span class="metric-label">Peak Long Run</span>
        <span class="metric-value">{{ overview.peak_long_run_km.toFixed(1) }} <span class="metric-unit">km</span></span>
      </div>
    </div>
  </el-card>
</template>

<script setup lang="ts">
import { computed } from "vue";
import type { PreviewOverview } from "../types/preview";

const props = defineProps<{
  overview: PreviewOverview;
  status: string;
  reviewScore: number;
}>();

const statusClass = computed(() => {
  switch (props.status) {
    case "READY": return "status-ready";
    case "READY_WITH_CONFIRMATION": return "status-confirm";
    case "NOT_READY": return "status-not-ready";
    default: return "";
  }
});

const statusLabel = computed(() => {
  switch (props.status) {
    case "READY": return "Ready";
    case "READY_WITH_CONFIRMATION": return "Needs Confirmation";
    case "NOT_READY": return "Not Ready";
    default: return props.status;
  }
});

const scoreLevel = computed(() => {
  if (props.reviewScore >= 7) return "score-high";
  if (props.reviewScore >= 4) return "score-mid";
  return "score-low";
});
</script>

<style scoped>
.overview-card {
  border-radius: 14px;
  border: 1px solid #e2ece0;
}

.overview-top {
  display: flex;
  justify-content: space-between;
  gap: 20px;
  align-items: flex-start;
}

/* Status Badge */
.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 12px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  margin-bottom: 12px;
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.status-ready {
  background: #ecfdf5;
  color: #059669;
}
.status-ready .status-dot { background: #059669; }

.status-confirm {
  background: #fffbeb;
  color: #d97706;
}
.status-confirm .status-dot { background: #d97706; }

.status-not-ready {
  background: #fef2f2;
  color: #dc2626;
}
.status-not-ready .status-dot { background: #dc2626; }

/* Plan Title */
.plan-title {
  margin: 0 0 4px;
  font-size: 20px;
  font-weight: 700;
  color: #1a2a16;
  letter-spacing: -0.02em;
}

.plan-structure {
  margin: 0;
  font-size: 13px;
  color: #6d8865;
}

/* Score Badge */
.score-badge {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-width: 64px;
  padding: 10px 14px;
  border-radius: 12px;
  flex-shrink: 0;
}

.score-badge.score-high {
  background: #ecfdf5;
  color: #059669;
}
.score-badge.score-mid {
  background: #fffbeb;
  color: #d97706;
}
.score-badge.score-low {
  background: #fef2f2;
  color: #dc2626;
}

.score-value {
  font-size: 22px;
  font-weight: 800;
  line-height: 1;
}

.score-label {
  font-size: 10px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-top: 4px;
  opacity: 0.75;
}

/* NOT_READY Alert */
.not-ready-alert {
  margin-top: 16px;
}

/* Metric Grid */
.metric-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
  margin-top: 18px;
}

.metric-card {
  background: #f6faf4;
  border: 1px solid #e2ece0;
  border-radius: 10px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.metric-label {
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: #7a9272;
}

.metric-value {
  font-size: 16px;
  font-weight: 700;
  color: #1a2a16;
}

.metric-unit {
  font-size: 12px;
  font-weight: 500;
  color: #7a9272;
}
</style>
