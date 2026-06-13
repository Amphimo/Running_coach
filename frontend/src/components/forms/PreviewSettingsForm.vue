<template>
  <div class="section-title">Preview Settings</div>
  <el-form-item label="Preview Weeks" prop="preview_weeks">
    <el-input-number v-model="form.preview_weeks" :min="1" :max="52" :step="1" controls-position="right" />
  </el-form-item>
  <p class="hint">How many weeks to generate and display now (may be shorter than your goal deadline).</p>
</template>

<script setup lang="ts">
import type { PreviewFormState } from "../../types/formState";

defineProps<{
  form: PreviewFormState;
}>();
</script>

<style scoped>
@import './form-sections.css';
</style>
