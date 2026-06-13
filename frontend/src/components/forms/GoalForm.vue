<template>
  <div class="section-title">Goal</div>
  <el-form-item label="Goal Type" prop="goal_type">
    <el-select v-model="form.goal_type">
      <el-option label="Distance Event" value="distance_event" />
      <el-option label="Time Goal" value="time_event" />
      <el-option label="Weekly Volume" value="weekly_km" />
    </el-select>
  </el-form-item>

  <template v-if="form.goal_type === 'distance_event'">
    <div class="grid">
      <el-form-item
        label="Target Distance (km)"
        prop="goal_distance_km"
        :class="{ 'review-field': highlightedFields.has('goal_distance_km') }"
      >
        <el-input-number v-model="form.goal_distance_km" :min="1" :precision="1" :step="0.5" controls-position="right" />
      </el-form-item>
      <el-form-item label="Deadline (weeks)" prop="deadline_weeks">
        <el-input-number v-model="form.deadline_weeks" :min="1" :step="1" controls-position="right" />
      </el-form-item>
    </div>
    <p class="hint">Your target training timeline in weeks.</p>
  </template>

  <template v-if="form.goal_type === 'time_event'">
    <el-form-item
      label="Target Distance (km)"
      prop="goal_time_distance_km"
      :class="{ 'review-field': highlightedFields.has('goal_distance_km') }"
    >
      <el-select v-model="form.goal_time_distance_km" allow-create filterable>
        <el-option :label="'5K'" :value="5" />
        <el-option :label="'10K'" :value="10" />
        <el-option :label="'Half Marathon'" :value="21.0975" />
        <el-option :label="'Marathon'" :value="42.195" />
      </el-select>
    </el-form-item>
    <el-form-item
      label="Target Time"
      :class="{ 'review-field': highlightedFields.has('target_time') }"
    >
      <div class="grid grid-3">
        <el-input-number v-model="form.goal_time_hours" :min="0" :max="10" :step="1" controls-position="right" placeholder="H" />
        <el-input-number v-model="form.goal_time_minutes" :min="0" :max="59" :step="1" controls-position="right" placeholder="M" />
        <el-input-number v-model="form.goal_time_seconds" :min="0" :max="59" :step="1" controls-position="right" placeholder="S" />
      </div>
    </el-form-item>
    <div class="grid">
      <el-form-item label="Deadline (weeks)" prop="deadline_weeks">
        <el-input-number v-model="form.deadline_weeks" :min="1" :step="1" controls-position="right" />
      </el-form-item>
    </div>
    <p class="hint">Your target training timeline in weeks.</p>
  </template>

  <template v-if="form.goal_type === 'weekly_km'">
    <div class="grid">
      <el-form-item label="Target Weekly Km" prop="goal_weekly_km">
        <el-input-number v-model="form.goal_weekly_km" :min="1" :precision="1" :step="1" controls-position="right" />
      </el-form-item>
      <el-form-item label="Deadline (weeks)" prop="deadline_weeks">
        <el-input-number v-model="form.deadline_weeks" :min="1" :step="1" controls-position="right" />
      </el-form-item>
    </div>
    <p class="hint">Your target training timeline in weeks.</p>
  </template>

  <el-form-item label="Performance Focus">
    <el-radio-group v-model="form.performance_focus">
      <el-radio-button :value="true">Performance / Racing</el-radio-button>
      <el-radio-button :value="false">Completion</el-radio-button>
    </el-radio-group>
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
</style>
