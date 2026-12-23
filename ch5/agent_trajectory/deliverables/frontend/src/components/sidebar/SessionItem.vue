<script setup>
/**
 * 会话项：状态圆点、标题、来源徽标、元信息、相对时间、当前高亮与删除入口。
 * 依据：design/05-frontend-design.md §4.12.3、§7、§8.2、§9.1。
 */
import { computed } from 'vue'
import { formatDuration } from '@/domain/format.js'

const props = defineProps({
  // SidebarItemVM
  item: {
    type: Object,
    required: true,
  },
  active: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['select', 'delete'])

const STATUS_LABELS = {
  success: '成功',
  failed: '失败',
  cancelled: '已取消',
  running: '进行中',
}

const STATUS_TONES = ['success', 'failed', 'cancelled', 'running']

const statusLabel = computed(() => {
  const status = props.item.status
  if (status && Object.prototype.hasOwnProperty.call(STATUS_LABELS, status)) {
    return STATUS_LABELS[status]
  }
  return status ? String(status) : '未知'
})

const statusText = computed(() => `状态：${statusLabel.value}`)

const statusDotClass = computed(() => {
  const status = props.item.status
  if (STATUS_TONES.includes(status)) {
    return `session-item__dot--${status}`
  }
  return 'session-item__dot--cancelled'
})

const isImported = computed(() => props.item.source === 'imported')

const sourceLabel = computed(() => (isImported.value ? '本地导入' : '示例'))

const sourceBadgeClass = computed(() =>
  isImported.value ? 'session-item__source--imported' : 'session-item__source--sample'
)

const roundCount = computed(() =>
  typeof props.item.roundCount === 'number' ? props.item.roundCount : 0
)

const callCount = computed(() => (typeof props.item.callCount === 'number' ? props.item.callCount : 0))

const metaText = computed(
  () =>
    `${roundCount.value} 轮 · ${callCount.value} 次调用 · ${formatDuration(props.item.totalDurationMs)}`
)

const deleteLabel = computed(() => `删除导入会话 ${props.item.title}`)

function handleSelect() {
  emit('select', props.item.sessionId)
}

function handleDelete() {
  emit('delete', props.item.sessionId)
}
</script>

<template>
  <li
    class="session-item"
    :class="{ 'session-item--active': props.active }"
  >
    <button
      type="button"
      class="session-item__main"
      :aria-current="props.active ? 'true' : undefined"
      @click="handleSelect"
    >
      <span class="session-item__row session-item__row--top">
        <span
          class="session-item__status"
          :title="statusText"
        >
          <span
            class="session-item__dot"
            :class="statusDotClass"
            aria-hidden="true"
          />
          <span class="sr-only">{{ statusText }}</span>
        </span>
        <span
          class="session-item__title"
          :title="props.item.title"
        >{{ props.item.title }}</span>
        <span
          class="session-item__source"
          :class="sourceBadgeClass"
        >{{ sourceLabel }}</span>
      </span>
      <span class="session-item__row session-item__row--meta">
        <span class="session-item__meta-text">{{ metaText }}</span>
        <span class="session-item__time">{{ props.item.relativeTime }}</span>
      </span>
    </button>

    <button
      v-if="isImported"
      type="button"
      class="session-item__delete"
      :aria-label="deleteLabel"
      :title="deleteLabel"
      @click.stop="handleDelete"
    >
      <svg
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
        <path d="M4 7h16" />
        <path d="M9 7V4h6v3" />
        <path d="M6 7l1 13h10l1-13" />
        <path d="M10 11v6M14 11v6" />
      </svg>
    </button>
  </li>
</template>

<style scoped>
.session-item {
  display: flex;
  align-items: center;
  gap: 2px;
  min-width: 0;
}

.session-item__main {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  min-height: 36px;
  padding: 8px 10px;
  color: var(--color-text-primary);
  text-align: left;
  background-color: transparent;
  border: none;
  border-radius: 10px;
  transition: background-color var(--transition-fast);
}

.session-item__main:hover {
  background-color: var(--color-bg-hover);
}

.session-item--active .session-item__main,
.session-item--active .session-item__main:hover {
  background-color: var(--color-bg-active);
}

.session-item--active .session-item__title {
  font-weight: var(--font-weight-semibold);
}

.session-item__row {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.session-item__status {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  width: 10px;
  height: 10px;
}

.session-item__dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background-color: var(--color-status-cancelled);
}

.session-item__dot--success {
  background-color: var(--color-status-success);
}

.session-item__dot--failed {
  background-color: var(--color-status-error);
}

.session-item__dot--cancelled {
  background-color: var(--color-status-cancelled);
}

.session-item__dot--running {
  background-color: var(--color-status-running);
}

.session-item__title {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-medium);
  line-height: 1.4;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.session-item__source {
  flex-shrink: 0;
  padding: 1px 6px;
  font-size: 10px;
  font-weight: var(--font-weight-semibold);
  line-height: 1.5;
  white-space: nowrap;
  border-radius: 6px;
}

.session-item__source--sample {
  color: var(--color-text-secondary);
  background-color: rgba(15, 23, 42, 0.06);
}

.session-item__source--imported {
  color: var(--color-accent-text);
  background-color: var(--color-accent-soft);
}

.session-item__row--meta {
  justify-content: space-between;
  gap: var(--space-2);
  font-size: var(--font-size-xs);
  line-height: 1.4;
  color: var(--color-text-tertiary);
}

.session-item__meta-text {
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-variant-numeric: tabular-nums;
}

.session-item__time {
  flex-shrink: 0;
  color: var(--color-text-tertiary);
  white-space: nowrap;
}

.session-item__delete {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  padding: 0;
  color: var(--color-text-tertiary);
  background-color: transparent;
  border: none;
  border-radius: 8px;
  transition: background-color var(--transition-fast), color var(--transition-fast);
}

.session-item__delete:hover {
  color: var(--color-status-error-text);
  background-color: var(--color-status-error-bg);
}
</style>
