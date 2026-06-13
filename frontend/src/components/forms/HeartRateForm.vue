<template>
  <div class="section-title">Heart Rate <span class="muted">(Optional)</span></div>
  <p class="hint">Optional — improves heart-rate zone accuracy.</p>
  <div class="grid grid-3">
    <el-form-item label="HR Max">
      <el-input-number v-model="form.hr_max" :min="80" :max="240" :step="1" controls-position="right" placeholder="bpm" />
    </el-form-item>
    <el-form-item label="HR Rest">
      <el-input-number v-model="form.hr_rest" :min="30" :max="120" :step="1" controls-position="right" placeholder="bpm" />
    </el-form-item>
    <el-form-item label="HR LTHR">
      <el-input-number v-model="form.hr_lthr" :min="80" :max="220" :step="1" controls-position="right" placeholder="bpm" />
    </el-form-item>
  </div>
</template>

<script setup lang="ts">
import type { PreviewFormState } from "../../types/formState";

defineProps<{
  form: PreviewFormState;
}>();
</script>

<style scoped>
@import './form-sections.css';

.muted {
  font-weight: 400;
  color: #8a9a82;
  font-size: 13px;
}
</style>
