<template>
  <PreviewPage />
</template>

<script setup lang="ts">
import PreviewPage from "./pages/PreviewPage.vue";
</script>

<style>
/* ===== Global Element Plus Overrides ===== */

/* Form items */
.el-form-item__label {
  font-weight: 600 !important;
  color: #3a5234 !important;
  padding-bottom: 2px !important;
}

.el-form-item {
  margin-bottom: 16px;
}

/* Input / Number / Select */
.el-input__wrapper,
.el-select__wrapper {
  box-shadow: 0 0 0 1px #dde8d8 inset !important;
  border-radius: 8px !important;
  transition: box-shadow 0.2s !important;
}

.el-input__wrapper:hover,
.el-select__wrapper:hover {
  box-shadow: 0 0 0 1px #bccdb4 inset !important;
}

.el-input__wrapper.is-focus,
.el-select__wrapper.is-focus {
  box-shadow: 0 0 0 1px #3b7a33 inset !important;
}

.el-input-number .el-input__wrapper {
  border-radius: 8px !important;
}

/* Input number buttons */
.el-input-number__increase,
.el-input-number__decrease {
  border-radius: 0 8px 8px 0 !important;
}

/* Tags */
.el-tag {
  border-radius: 6px !important;
  font-weight: 600 !important;
}

/* Cards */
.el-card {
  border-radius: 14px !important;
  border: 1px solid #e2ece0 !important;
}

/* Collapse */
.el-collapse {
  border-top: none !important;
  border-bottom: none !important;
}

.el-collapse-item__header {
  border-bottom: 1px solid #e2ece0 !important;
}

.el-collapse-item__wrap {
  border-bottom: none !important;
}

/* Alerts */
.el-alert {
  border-radius: 10px !important;
}

.el-alert--error {
  background: #fef2f2 !important;
  border: 1px solid #fecaca !important;
}

.el-alert--warning {
  background: #fffbeb !important;
  border: 1px solid #fde68a !important;
}

.el-alert--success {
  background: #f0fdf4 !important;
  border: 1px solid #bbf7d0 !important;
}

.el-alert--info {
  background: #f9fafb !important;
  border: 1px solid #e5e7eb !important;
}

/* Descriptions */
.el-descriptions {
  --el-descriptions-table-border-color: #e2ece0;
}

/* Radio group */
.el-radio-button__inner {
  border-radius: 8px !important;
}

.el-radio-group {
  gap: 6px;
  display: flex;
  flex-wrap: wrap;
}

.el-radio-button:first-child .el-radio-button__inner {
  border-radius: 8px !important;
  border-left: 1px solid #dde8d8 !important;
}

.el-radio-button:last-child .el-radio-button__inner {
  border-radius: 8px !important;
}

.el-radio-button__inner {
  border: 1px solid #dde8d8 !important;
  padding: 8px 16px !important;
  box-shadow: none !important;
  font-weight: 500 !important;
  color: #5a7352 !important;
  background: #fafcfa !important;
}

.el-radio-button.is-active .el-radio-button__inner {
  background: #3b7a33 !important;
  border-color: #3b7a33 !important;
  color: white !important;
  box-shadow: none !important;
}

/* Select dropdown */
.el-select-dropdown__item.selected {
  color: #3b7a33 !important;
  font-weight: 600 !important;
}

.el-select-dropdown__item.hover {
  background: #f0f7ee !important;
}

/* Switch */
.el-switch.is-checked .el-switch__core {
  background-color: #3b7a33 !important;
  border-color: #3b7a33 !important;
}
</style>
