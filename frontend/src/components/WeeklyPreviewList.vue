<template>
  <div class="weekly-panel">
    <h2 class="section-heading">Weekly Preview</h2>

    <el-collapse v-model="activeWeeks" class="weekly-accordion">
      <el-collapse-item
        v-for="week in weeks"
        :key="week.week_number"
        :name="week.week_number"
      >
        <template #title>
          <div class="collapse-header">
            <div class="collapse-title-left">
              <span class="week-num">Week {{ week.week_number }}</span>
              <el-tag class="km-tag" size="small" effect="plain">{{ week.target_weekly_km.toFixed(1) }} km</el-tag>
            </div>
            <div class="collapse-meta">
              <span class="meta-chip">
                <svg viewBox="0 0 16 16" fill="none" width="12" height="12"><circle cx="8" cy="8" r="6" stroke="currentColor" stroke-width="1.2"/><path d="M8 4v4l3 2" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/></svg>
                {{ week.longest_run_km.toFixed(1) }} km
              </span>
              <span v-if="week.quality_sessions.length" class="meta-chip">
                <svg viewBox="0 0 16 16" fill="none" width="12" height="12"><polygon points="8,2 10,6 14,6 11,9 12,13 8,10.5 4,13 5,9 2,6 6,6" fill="currentColor"/></svg>
                {{ week.quality_sessions.length }} quality
              </span>
            </div>
          </div>
        </template>

        <p class="week-summary">{{ week.summary }}</p>

        <div class="week-details">
          <div class="detail-row">
            <span class="detail-label">Longest Run</span>
            <span class="detail-value">{{ week.longest_run_km.toFixed(1) }} km</span>
          </div>
          <div class="detail-row">
            <span class="detail-label">Quality Sessions</span>
            <span class="detail-value">{{ formatList(week.quality_sessions) }}</span>
          </div>
          <div class="detail-row">
            <span class="detail-label">Workout Types</span>
            <span class="detail-value">{{ formatList(week.workout_types) }}</span>
          </div>
        </div>
      </el-collapse-item>
    </el-collapse>
  </div>
</template>

<script setup lang="ts">
import { ref } from "vue";
import type { PreviewWeek } from "../types/preview";

const props = defineProps<{
  weeks: PreviewWeek[];
}>();

// First 2 weeks expanded by default
const activeWeeks = ref<number[]>(
  props.weeks.slice(0, 2).map((w) => w.week_number)
);

function formatList(values: string[]): string {
  return values.length ? values.join(", ") : "None";
}
</script>

<style scoped>
.weekly-panel {
  display: grid;
  gap: 0;
}

.section-heading {
  font-size: 16px;
  font-weight: 700;
  color: #1a2a16;
  margin: 0 0 12px;
}

/* Accordion overrides */
.weekly-accordion {
  --el-collapse-header-bg-color: #ffffff;
  --el-collapse-content-bg-color: #fafcfa;
  border: 1px solid #e2ece0;
  border-radius: 14px;
  overflow: hidden;
}

.weekly-accordion :deep(.el-collapse-item__header) {
  padding: 4px 16px;
  height: auto;
  border-bottom: 1px solid #e2ece0;
  font-weight: 500;
}

.weekly-accordion :deep(.el-collapse-item__content) {
  padding: 16px 20px;
  font-size: 14px;
}

.weekly-accordion :deep(.el-collapse-item__wrap) {
  border-bottom: none;
}

.weekly-accordion :deep(.el-collapse-item:last-child .el-collapse-item__header) {
  border-bottom: 1px solid #e2ece0;
}

.collapse-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  width: 100%;
  gap: 16px;
  padding-right: 8px;
}

.collapse-title-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.week-num {
  font-size: 14px;
  font-weight: 600;
  color: #1a2a16;
}

.km-tag {
  --el-tag-bg-color: #ecf5ea;
  --el-tag-border-color: #c9dbc2;
  --el-tag-text-color: #3b7a33;
  font-weight: 600;
  border-radius: 6px;
}

.collapse-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
}

.meta-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: #6d8865;
  white-space: nowrap;
}

/* Summary */
.week-summary {
  margin: 0 0 14px;
  font-size: 14px;
  color: #3a5234;
  line-height: 1.6;
}

/* Details */
.week-details {
  display: grid;
  gap: 8px;
}

.detail-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.detail-label {
  font-size: 12px;
  font-weight: 600;
  color: #7a9272;
  min-width: 110px;
  flex-shrink: 0;
}

.detail-value {
  font-size: 13px;
  color: #2a4424;
}
</style>
