<template>
  <div class="section-title">Training Preferences</div>
  <div class="grid">
    <el-form-item label="Weekly Days" prop="weekly_days">
      <el-input-number v-model="form.weekly_days" :min="2" :max="7" :step="1" controls-position="right" />
    </el-form-item>
    <el-form-item label="Long Run Day">
      <el-select v-model="form.long_run_day">
        <el-option v-for="day in dayOptions" :key="day" :label="day" :value="day" />
      </el-select>
    </el-form-item>
    <el-form-item label="Injury Risk">
      <el-select v-model="form.injury_risk">
        <el-option label="Low" value="low" />
        <el-option label="Normal" value="normal" />
        <el-option label="High" value="high" />
      </el-select>
    </el-form-item>
    <el-form-item label="Max Minutes / Session" prop="max_minutes_per_session">
      <el-input-number v-model="form.max_minutes_per_session" :min="10" :step="5" controls-position="right" />
    </el-form-item>
  </div>
  <el-form-item label="Dislike Long Intervals">
    <el-switch v-model="form.dislike_long_intervals" />
  </el-form-item>
  <el-form-item label="Preferred Interval Duration (sec)">
    <el-input-number v-model="form.preferred_interval_seconds" :min="5" :max="180" :step="5" controls-position="right" />
  </el-form-item>
</template>

<script setup lang="ts">
import type { PreviewFormState } from "../../types/formState";

defineProps<{
  form: PreviewFormState;
}>();

const dayOptions = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
</script>

<style scoped>
@import './form-sections.css';
</style>
