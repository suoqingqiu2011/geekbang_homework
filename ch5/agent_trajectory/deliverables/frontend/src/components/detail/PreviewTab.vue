<script setup>
/**
 * 预览标签页：纯文本 / 格式化 JSON 展示，保留换行与空白，不执行 HTML。
 * 依据：design/05-frontend-design.md §4.11.3、§9.1。
 */
import { computed } from 'vue'
import JsonViewer from '@/components/common/JsonViewer.vue'

const props = defineProps({
  preview: {
    type: String,
    default: null,
  },
})

const isEmpty = computed(
  () => props.preview === null || props.preview === undefined || props.preview === ''
)

// 去空白后以 { 或 [ 开头时尝试解析为 JSON；失败或非容器类型回退为普通文本
const parsedJson = computed(() => {
  if (typeof props.preview !== 'string') return null
  const trimmed = props.preview.trim()
  if (!trimmed.startsWith('{') && !trimmed.startsWith('[')) return null
  try {
    const parsed = JSON.parse(trimmed)
    if (parsed !== null && typeof parsed === 'object') return parsed
    return null
  } catch {
    return null
  }
})
</script>

<template>
  <div class="preview-tab">
    <p
      v-if="isEmpty"
      class="preview-empty"
    >
      暂无预览
    </p>
    <JsonViewer
      v-else-if="parsedJson !== null"
      :value="parsedJson"
    />
    <pre
      v-else
      class="preview-text"
    >{{ preview }}</pre>
  </div>
</template>

<style scoped>
.preview-tab {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  min-width: 0;
}

.preview-empty {
  margin: 0;
  padding: var(--space-8) 0;
  text-align: center;
  font-size: var(--font-size-sm);
  line-height: 1.45;
  color: var(--color-text-tertiary);
}

.preview-text {
  margin: 0;
  padding: 12px 14px;
  font-family: var(--font-mono);
  font-size: var(--font-size-sm);
  line-height: 1.6;
  color: var(--color-text-primary);
  background-color: var(--color-bg-subtle);
  border: var(--border-width) solid var(--color-border-subtle);
  border-radius: 10px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
}
</style>
