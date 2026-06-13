，<template>
  <div class="section-title">Runner Profile</div>
  <el-form-item label="Name" prop="name">
    <el-input v-model="form.name" placeholder="Your nickname" />
  </el-form-item>

  <div class="grid">
    <el-form-item
      label="Current Weekly Km"
      prop="current_weekly_km"
      :class="{ 'review-field': highlightedFields.has('current_weekly_km') }"
    >
      <el-input-number v-model="form.current_weekly_km" :min="0" :precision="1" :step="0.5" controls-position="right" />
    </el-form-item>
    <el-form-item
      label="Longest Run Km"
      prop="longest_run_km"
      :class="{ 'review-field': highlightedFields.has('longest_run_km') }"
    >
      <el-input-number v-model="form.longest_run_km" :min="0" :precision="1" :step="0.5" controls-position="right" />
    </el-form-item>
  </div>

  <div class="section-title section-title--sub">Current Running Ability</div>
  <p class="hint">No official 5K result needed. Enter any recent run you completed comfortably or at moderate effort — we'll estimate your 5K time from it. Only used as a rough planning input.</p>

  <el-form-item label="Recent Run Distance (km)" prop="recent_run_distance_km">
    <el-input-number v-model="form.recent_run_distance_km" :min="0.5" :max="100" :precision="1" :step="0.5" controls-position="right" placeholder="e.g. 5.0" />
  </el-form-item>

  <el-form-item label="Time">
    <div class="grid grid-3">
      <el-input-number v-model="form.recent_run_hours" :min="0" :max="24" :step="1" controls-position="right" placeholder="H" />
      <el-input-number v-model="form.recent_run_minutes" :min="0" :max="59" :step="1" controls-position="right" placeholder="M" />
      <el-input-number v-model="form.recent_run_seconds" :min="0" :max="59" :step="1" controls-position="right" placeholder="S" />
    </div>
    <p class="hint hint--inline">e.g. 5 km in 28:30, 8 km in 52:00, 10 km in 65:00. Leave empty to skip ability estimate.</p>
  </el-form-item>
</template>

<script setup lang="ts">
import type { PreviewFormState } from "../../types/formState";

defineProps<{
  form: PreviewFormState;
  highlightedFields: Set<string>;
}>();
</script>

<style scoped>
@import './form-sections.css';

.section-title--sub {
  font-size: 12px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #7a9272;
  border-bottom: none;
  margin-bottom: 8px;
  padding-bottom: 0;
}

.hint--inline {
  margin: 4px 0 0;
}
</style>
