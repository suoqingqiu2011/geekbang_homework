<script setup>
/**
 * 转换结果摘要列表：会话数、调用数与数据集保存说明。
 * 依据：design/05-frontend-design.md §4.12.4。
 */
defineProps({
  sessionCount: {
    type: Number,
    default: 0,
  },
  callCount: {
    type: Number,
    default: 0,
  },
})
</script>

<template>
  <ul class="import-dialog__result-list">
    <li>会话数：{{ sessionCount }}</li>
    <li>调用数：{{ callCount }}</li>
    <li>数据集 JSON：已保存到本地导入数据，可下载副本</li>
  </ul>
</template>

<style scoped>
.import-dialog__result-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding-left: 18px;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  list-style: disc;
}
</style>
