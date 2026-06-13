<template>
  <div class="warning-panel">
    <h2 class="section-heading">Warnings &amp; Confirmation</h2>

    <div v-if="!warnings.length" class="warning-empty">
      <svg viewBox="0 0 20 20" fill="none" width="18" height="18"><circle cx="10" cy="10" r="8" stroke="#059669" stroke-width="1.5"/><path d="M7 10l2 2 4-4" stroke="#059669" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
      <span>No major warnings.</span>
    </div>

    <div v-else class="warning-list">
      <div
        v-for="(warning, idx) in classifiedWarnings"
        :key="idx"
        class="warning-item"
        :class="'severity-' + warning.severity"
      >
        <span class="warning-icon">
          <svg v-if="warning.severity === 'error'" viewBox="0 0 20 20" fill="none" width="16" height="16"><circle cx="10" cy="10" r="8" stroke="#dc2626" stroke-width="1.5"/><line x1="7" y1="7" x2="13" y2="13" stroke="#dc2626" stroke-width="1.5" stroke-linecap="round"/><line x1="13" y1="7" x2="7" y2="13" stroke="#dc2626" stroke-width="1.5" stroke-linecap="round"/></svg>
          <svg v-else-if="warning.severity === 'warning'" viewBox="0 0 20 20" fill="none" width="16" height="16"><path d="M10 3L2 17h16L10 3z" stroke="#d97706" stroke-width="1.5" fill="#fffbeb"/><line x1="10" y1="8" x2="10" y2="12" stroke="#d97706" stroke-width="1.5" stroke-linecap="round"/><circle cx="10" cy="14" r="0.8" fill="#d97706"/></svg>
          <svg v-else viewBox="0 0 20 20" fill="none" width="16" height="16"><circle cx="10" cy="10" r="8" stroke="#6b7280" stroke-width="1.5"/><line x1="10" y1="7" x2="10" y2="11" stroke="#6b7280" stroke-width="1.5" stroke-linecap="round"/><circle cx="10" cy="14" r="0.8" fill="#6b7280"/></svg>
        </span>
        <span class="warning-text">{{ warning.text }}</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{
  warnings: string[];
}>();

interface ClassifiedWarning {
  text: string;
  severity: "error" | "warning" | "info";
}

const errorPatterns = [
  /not ready/i,
  /infeasib/i,
  /impossible/i,
  /significantly below/i,
  /unrealistic/i,
  /incomplete/i,
  /inconsistent/i,
];

const warningPatterns = [
  /aggressive/i,
  /higher.*volume/i,
  /timeline.*below/i,
  /risky/i,
  /caution/i,
  /risk/i,
  /insufficient/i,
];

function classifyWarning(text: string): ClassifiedWarning {
  const lower = text.toLowerCase();
  if (errorPatterns.some((p) => p.test(lower))) {
    return { text, severity: "error" };
  }
  if (warningPatterns.some((p) => p.test(lower))) {
    return { text, severity: "warning" };
  }
  return { text, severity: "info" };
}

const classifiedWarnings = computed(() =>
  props.warnings.map(classifyWarning)
);
</script>

<style scoped>
.warning-panel {
  display: grid;
  gap: 12px;
}

.section-heading {
  font-size: 16px;
  font-weight: 700;
  color: #1a2a16;
  margin: 0;
}

.warning-empty {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 14px 16px;
  background: #f6faf4;
  border: 1px solid #d1f0dd;
  border-radius: 10px;
  color: #059669;
  font-size: 14px;
  font-weight: 500;
}

.warning-list {
  display: grid;
  gap: 8px;
}

.warning-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  border-radius: 10px;
  font-size: 13px;
  line-height: 1.5;
}

.warning-icon {
  flex-shrink: 0;
  margin-top: 1px;
}

.warning-text {
  flex: 1;
}

.severity-error {
  background: #fef2f2;
  border: 1px solid #fecaca;
  color: #991b1b;
}

.severity-warning {
  background: #fffbeb;
  border: 1px solid #fde68a;
  color: #92400e;
}

.severity-info {
  background: #f9fafb;
  border: 1px solid #e5e7eb;
  color: #4b5563;
}
</style>
