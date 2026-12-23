<script setup>
/**
 * 原始内容标签页：格式化 JSON / 纯文本展示，支持复制并给出成功/失败反馈。
 * 依据：design/05-frontend-design.md §4.11.4、§8.2、§9.1。
 * 安全：仅文本插值，禁止 v-html；复制失败时使用 Selection/Range 选中文本，不使用 execCommand。
 */
import { computed, onBeforeUnmount, ref } from 'vue'
import JsonViewer from '@/components/common/JsonViewer.vue'

const props = defineProps({
  // 任意类型（Object | string | null）
  raw: {
    type: null,
    default: null,
  },
})

const rootRef = ref(null)
const copyFeedback = ref('')
let feedbackTimer = null

const isEmpty = computed(() => props.raw === null || props.raw === undefined || props.raw === '')

function stringifySafe(value) {
  try {
    const text = JSON.stringify(value, null, 2)
    if (typeof text === 'string') return text
  } catch {
    // 循环引用/BigInt 等无法 stringify 时降级为 String
  }
  try {
    return String(value)
  } catch {
    return ''
  }
}

// display: null 表示空态；否则 { isJson, value, text }
const display = computed(() => {
  if (isEmpty.value) return null
  if (typeof props.raw === 'string') {
    try {
      const parsed = JSON.parse(props.raw)
      return { isJson: true, value: parsed, text: stringifySafe(parsed) }
    } catch {
      // 非 JSON 字符串：原样纯文本展示，避免 JsonViewer 再对字符串加引号
      return { isJson: false, value: props.raw, text: props.raw }
    }
  }
  return { isJson: true, value: props.raw, text: stringifySafe(props.raw) }
})

function clearFeedbackTimer() {
  if (feedbackTimer !== null) {
    clearTimeout(feedbackTimer)
    feedbackTimer = null
  }
}

function setFeedback(message) {
  copyFeedback.value = message
  clearFeedbackTimer()
  feedbackTimer = setTimeout(() => {
    copyFeedback.value = ''
    feedbackTimer = null
  }, 2000)
}

// 复制失败时选中 <pre> 内文本，便于用户手动复制
function selectPreText() {
  const root = rootRef.value
  if (!root) return
  const pre = root.querySelector('pre')
  if (!pre) return
  try {
    const selection = typeof window.getSelection === 'function' ? window.getSelection() : null
    if (!selection) return
    const range = document.createRange()
    range.selectNodeContents(pre)
    selection.removeAllRanges()
    selection.addRange(range)
  } catch {
    // 选区不可用时忽略，仅保留失败提示
  }
}

async function copyRaw() {
  const text = display.value ? display.value.text : ''
  let copied = false
  try {
    if (
      typeof navigator !== 'undefined' &&
      navigator.clipboard &&
      typeof navigator.clipboard.writeText === 'function'
    ) {
      await navigator.clipboard.writeText(text)
      copied = true
    }
  } catch {
    copied = false
  }
  if (copied) {
    setFeedback('已复制')
  } else {
    setFeedback('复制失败，请手动选择文本复制')
    selectPreText()
  }
}

onBeforeUnmount(clearFeedbackTimer)
</script>

<template>
  <div
    ref="rootRef"
    class="raw-tab"
  >
    <p
      v-if="display === null"
      class="raw-empty"
    >
      暂无原始内容
    </p>
    <template v-else>
      <div class="raw-tab__toolbar">
        <span
          class="raw-tab__feedback"
          role="status"
          aria-live="polite"
        >{{ copyFeedback }}</span>
        <button
          type="button"
          class="raw-tab__copy"
          aria-label="复制原始内容"
          @click="copyRaw"
        >
          <svg
            class="raw-tab__copy-icon"
            width="14"
            height="14"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
            focusable="false"
          >
            <rect
              x="9"
              y="9"
              width="11"
              height="11"
              rx="2"
            />
            <path d="M5 15V5a2 2 0 0 1 2-2h10" />
          </svg>
          <span>复制</span>
        </button>
      </div>
      <JsonViewer
        v-if="display.isJson"
        :value="display.value"
      />
      <pre
        v-else
        class="raw-text"
        tabindex="0"
      >{{ display.value }}</pre>
    </template>
  </div>
</template>

<style scoped>
.raw-tab {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  min-width: 0;
}

.raw-empty {
  margin: 0;
  padding: var(--space-8) 0;
  text-align: center;
  font-size: var(--font-size-sm);
  line-height: 1.45;
  color: var(--color-text-tertiary);
}

.raw-tab__toolbar {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--space-2);
  min-height: 30px;
  min-width: 0;
}

.raw-tab__feedback {
  min-width: 0;
  font-size: var(--font-size-xs);
  line-height: 1.4;
  color: var(--color-text-secondary);
  overflow-wrap: anywhere;
}

.raw-tab__copy {
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
  gap: 6px;
  min-height: 30px;
  padding: 0 10px;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  line-height: 1.45;
  color: var(--color-text-primary);
  background-color: var(--color-bg);
  border: var(--border-width) solid var(--color-border-strong);
  border-radius: 8px;
  transition: background-color var(--transition-fast), border-color var(--transition-fast);
}

.raw-tab__copy:hover {
  background-color: var(--color-bg-subtle);
}

.raw-tab__copy-icon {
  flex-shrink: 0;
}

.raw-text {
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
