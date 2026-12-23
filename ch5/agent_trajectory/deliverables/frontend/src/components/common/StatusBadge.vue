<script setup>
/**
 * 状态徽标：圆点 + 文本文案（不只依赖颜色）。
 * 依据：design/05-frontend-design.md §4.2、§7.2、§8.2。
 * 文案映射：call → 已完成/失败/已取消/进行中；session → 成功/失败/已取消/进行中；
 * 未知状态回退显示原状态字符串（不出现 undefined）。
 */
import { computed } from 'vue'

const props = defineProps({
  status: {
    type: String,
    required: true,
  },
  scope: {
    type: String,
    default: 'call',
  },
})

const CALL_LABELS = {
  success: '已完成',
  error: '失败',
  cancelled: '已取消',
  running: '进行中',
}

const SESSION_LABELS = {
  success: '成功',
  failed: '失败',
  cancelled: '已取消',
  running: '进行中',
}

// 状态 → 色调（用于映射对应颜色令牌；失败类状态统一使用 error 色）
const TONE_BY_STATUS = {
  success: 'success',
  error: 'error',
  failed: 'error',
  cancelled: 'cancelled',
  running: 'running',
}

const normalizedScope = computed(() => (props.scope === 'session' ? 'session' : 'call'))

const normalizedStatus = computed(() => {
  if (props.status === null || props.status === undefined) return ''
  return String(props.status)
})

const label = computed(() => {
  const map = normalizedScope.value === 'session' ? SESSION_LABELS : CALL_LABELS
  const key = normalizedStatus.value
  if (key && Object.prototype.hasOwnProperty.call(map, key)) {
    return map[key]
  }
  return key || '未知状态'
})

const tone = computed(() => {
  const key = normalizedStatus.value
  if (key && Object.prototype.hasOwnProperty.call(TONE_BY_STATUS, key)) {
    return TONE_BY_STATUS[key]
  }
  return 'neutral'
})
</script>

<template>
  <span
    class="status-badge"
    :class="`status-badge--${tone}`"
    :data-status="normalizedStatus"
    :data-scope="normalizedScope"
  >
    <span
      class="status-badge__dot"
      aria-hidden="true"
    />
    <span class="status-badge__label">{{ label }}</span>
  </span>
</template>

<style scoped>
.status-badge {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  padding: 2px 7px;
  border-radius: 6px;
  font-size: var(--font-size-xs);
  line-height: 1.4;
  font-weight: var(--font-weight-semibold);
  white-space: nowrap;
}

.status-badge__dot {
  flex-shrink: 0;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background-color: currentColor;
}

.status-badge__label {
  line-height: inherit;
}

.status-badge--success {
  color: var(--color-status-success-text);
  background-color: var(--color-status-success-bg);
}

.status-badge--success .status-badge__dot {
  background-color: var(--color-status-success);
}

.status-badge--error {
  color: var(--color-status-error-text);
  background-color: var(--color-status-error-bg);
}

.status-badge--error .status-badge__dot {
  background-color: var(--color-status-error);
}

.status-badge--cancelled {
  color: var(--color-status-cancelled-text);
  background-color: var(--color-status-cancelled-bg);
}

.status-badge--cancelled .status-badge__dot {
  background-color: var(--color-status-cancelled);
}

.status-badge--running {
  color: var(--color-status-running-text);
  background-color: var(--color-status-running-bg);
}

.status-badge--running .status-badge__dot {
  background-color: var(--color-status-running);
}

/* 未知状态：中性灰，仍显示原状态文本 */
.status-badge--neutral {
  color: var(--color-status-cancelled-text);
  background-color: var(--color-status-cancelled-bg);
}

.status-badge--neutral .status-badge__dot {
  background-color: var(--color-status-cancelled);
}
</style>
