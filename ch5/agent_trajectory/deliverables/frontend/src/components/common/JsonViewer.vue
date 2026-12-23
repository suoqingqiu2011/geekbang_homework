<script setup>
/**
 * JSON 查看器：将任意值格式化为 JSON 文本，通过 <pre><code> 纯文本插值渲染。
 * 依据：design/05-frontend-design.md §4.2、§4.11.3、§4.11.4、§9.1。
 * 安全：禁止 v-html / innerHTML，内容一律以文本节点输出，不执行 HTML/脚本。
 */
import { computed } from 'vue'

const props = defineProps({
  // 任意类型；默认 null（空值安全处理）
  value: {
    type: null,
    default: null,
  },
  label: {
    type: String,
    default: '',
  },
})

function formatValue(value) {
  if (value === null || value === undefined) {
    return ''
  }
  try {
    const text = JSON.stringify(value, null, 2)
    if (typeof text === 'string') {
      return text
    }
    // 如函数/Symbol 等 stringify 返回 undefined 的情况，降级为 String(value)
    return String(value)
  } catch {
    // 如循环引用、BigInt 等无法 stringify 的情况，降级为 String(value)
    try {
      return String(value)
    } catch {
      return ''
    }
  }
}

const formatted = computed(() => formatValue(props.value))
</script>

<template>
  <div class="json-viewer">
    <div
      v-if="label"
      class="json-viewer__label"
    >
      {{ label }}
    </div>
    <pre
      class="json-viewer__pre"
      tabindex="0"
      :aria-label="label || undefined"
    ><code class="json-viewer__code">{{ formatted }}</code></pre>
  </div>
</template>

<style scoped>
.json-viewer {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.json-viewer__label {
  font-size: var(--font-size-xs);
  line-height: 1.4;
  color: var(--color-text-secondary);
  font-weight: var(--font-weight-semibold);
}

.json-viewer__pre {
  margin: 0;
  padding: 12px 14px;
  max-height: 100%;
  overflow: auto;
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

.json-viewer__code {
  font-family: inherit;
  font-size: inherit;
  white-space: inherit;
  overflow-wrap: inherit;
}
</style>
