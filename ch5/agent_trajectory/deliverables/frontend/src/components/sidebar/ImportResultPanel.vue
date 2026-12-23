<script setup>
/**
 * 转换结果面板：展示转换完成摘要（ImportResultSummary）并提供下载 JSON 操作。
 * 依据：design/05-frontend-design.md §4.12.4、§6.6。
 */
import { computed } from 'vue'
import ImportResultSummary from '@/components/sidebar/ImportResultSummary.vue'

const props = defineProps({
  // 最近一次转换结果（含后端生成的 schema v1.0 dataset）
  result: {
    type: Object,
    default: null,
  },
})

const dataset = computed(() =>
  props.result && typeof props.result.dataset === 'object' ? props.result.dataset : null
)

const summary = computed(() => {
  const value = dataset.value
  if (!value) return null
  const sessions = Array.isArray(value.sessions) ? value.sessions : []
  const callCount = sessions.reduce(
    (total, session) => total + (Array.isArray(session?.calls) ? session.calls.length : 0),
    0
  )
  const sessionIds = sessions
    .map((session) => session?.id)
    .filter((id) => typeof id === 'string' && id !== '')
  return { sessionCount: sessions.length, callCount, sessionIds }
})

function downloadDataset() {
  const data = dataset.value
  if (!data) return
  const sessionId = summary.value?.sessionIds?.[0] || 'dsh'
  const firstSession = Array.isArray(data.sessions) ? data.sessions[0] : null
  const agent = firstSession && typeof firstSession.agent === 'string' ? firstSession.agent : ''
  const prefix = ['pi', 'qoder', 'codex'].includes(agent) ? agent : 'dsh'
  const text = JSON.stringify(data, null, 2)
  const canCreateObjectUrl =
    typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function'
  const href = canCreateObjectUrl
    ? URL.createObjectURL(new Blob([text], { type: 'application/json' }))
    : `data:application/json;charset=utf-8,${encodeURIComponent(text)}`
  const link = document.createElement('a')
  link.href = href
  link.download = `${prefix}-dataset-${sessionId}.json`
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  if (canCreateObjectUrl && typeof URL.revokeObjectURL === 'function') {
    URL.revokeObjectURL(href)
  }
}
</script>

<template>
  <div
    class="import-dialog__result"
    role="status"
  >
    <p class="import-dialog__result-title">
      转换完成，已按 schema v1.0 生成数据集并导入
    </p>
    <ImportResultSummary
      :session-count="summary?.sessionCount ?? 0"
      :call-count="summary?.callCount ?? 0"
    />
    <button
      type="button"
      class="import-dialog__btn import-dialog__download"
      @click="downloadDataset"
    >
      下载 JSON
    </button>
  </div>
</template>

<style scoped>
.import-dialog__result {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--space-2);
  padding: 14px 16px;
  background-color: var(--color-bg-subtle);
  border: var(--border-width) solid var(--color-border-subtle);
  border-radius: 12px;
}

.import-dialog__result-title {
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.import-dialog__download {
  align-self: flex-start;
  min-height: 34px;
  padding: 0 16px;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-accent-text);
  background-color: var(--color-accent-soft);
  border: var(--border-width) solid transparent;
  border-radius: var(--radius-md);
  transition: background-color var(--transition-fast), border-color var(--transition-fast),
    box-shadow var(--transition-fast);
}

.import-dialog__download:hover {
  background-color: #e2ebff;
}
</style>
