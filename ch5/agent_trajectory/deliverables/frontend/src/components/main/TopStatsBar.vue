<script setup>
/**
 * 顶部统计栏：会话标题/状态、搜索框、详情切换按钮、全局统计胶囊与数据告警徽标。
 * 依据：design/05-frontend-design.md §4.5、§7.5、§8.2、§9.1。
 * 安全：所有文本均以插值输出，不渲染 HTML。
 */
import { computed } from 'vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import { formatDuration } from '@/domain/format.js'

const props = defineProps({
  session: {
    type: Object,
    default: null,
  },
  summary: {
    type: Object,
    default: null,
  },
  searchQuery: {
    type: String,
    default: '',
  },
  warningsCount: {
    type: Number,
    default: 0,
  },
  showDetailToggle: {
    type: Boolean,
    default: false,
  },
  detailOpen: {
    type: Boolean,
    default: true,
  },
  warningsTitle: {
    type: String,
    default: '',
  },
})

const emit = defineEmits(['update:searchQuery', 'toggleDetail'])

const sessionTitle = computed(() => {
  const title = props.session && props.session.title
  return typeof title === 'string' && title.trim() !== '' ? title : '未命名会话'
})

const sessionStatus = computed(() => {
  const status = props.session && props.session.status
  return typeof status === 'string' ? status : ''
})

const durationText = computed(() => {
  if (!props.summary) return '—'
  return formatDuration(props.summary.totalDurationMs)
})

const roundCountText = computed(() => {
  if (!props.summary) return '—'
  const count = props.summary.roundCount
  return count === null || count === undefined ? '—' : `${count} 轮`
})

const callCountText = computed(() => {
  if (!props.summary) return '—'
  const count = props.summary.callCount
  return count === null || count === undefined ? '—' : `${count} 次`
})

const statusBreakdown = computed(() => {
  if (!props.summary) return '—'
  const counts = props.summary.statusCounts || {}
  const parts = [`成功 ${counts.success ?? 0}`, `失败 ${counts.error ?? 0}`]
  if ((counts.cancelled ?? 0) > 0) parts.push(`已取消 ${counts.cancelled}`)
  if ((counts.running ?? 0) > 0) parts.push(`进行中 ${counts.running}`)
  return parts.join(' · ')
})

const warningTitleText = computed(() => {
  if (props.warningsTitle) return props.warningsTitle
  return `共 ${props.warningsCount} 条数据校验告警`
})

function onSearchInput(event) {
  emit('update:searchQuery', event.target.value)
}

function onClearSearch() {
  emit('update:searchQuery', '')
}

function onToggleDetail() {
  emit('toggleDetail')
}
</script>

<template>
  <header class="stats-bar">
    <div class="stats-bar__row stats-bar__row--top">
      <h1
        class="stats-bar__title"
        :title="sessionTitle"
      >
        {{ sessionTitle }}
      </h1>
      <StatusBadge
        v-if="sessionStatus"
        class="stats-bar__status"
        :status="sessionStatus"
        scope="session"
      />
      <div class="stats-bar__actions">
        <div class="stats-bar__search">
          <svg
            class="stats-bar__search-icon"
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
            <circle
              cx="11"
              cy="11"
              r="7"
            />
            <path d="M21 21l-4.35-4.35" />
          </svg>
          <input
            class="stats-bar__search-input"
            type="search"
            aria-label="搜索调用"
            placeholder="搜索名称、摘要、ID、类型…"
            :value="searchQuery"
            @input="onSearchInput"
          >
          <button
            type="button"
            class="stats-bar__search-clear"
            aria-label="清除搜索"
            @click="onClearSearch"
          >
            <svg
              width="12"
              height="12"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              aria-hidden="true"
              focusable="false"
            >
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        </div>
        <button
          v-if="showDetailToggle"
          type="button"
          class="stats-bar__detail-toggle"
          :class="{ 'is-open': detailOpen }"
          :aria-expanded="detailOpen ? 'true' : 'false'"
          @click="onToggleDetail"
        >
          详情
        </button>
      </div>
    </div>

    <div class="stats-bar__row stats-bar__row--stats">
      <span class="stats-bar__pill">
        <span class="stats-bar__pill-label">时长</span>
        <span class="stats-bar__pill-value tabular-nums">{{ durationText }}</span>
      </span>
      <span class="stats-bar__pill">
        <span class="stats-bar__pill-label">轮次</span>
        <span class="stats-bar__pill-value tabular-nums">{{ roundCountText }}</span>
      </span>
      <span class="stats-bar__pill">
        <span class="stats-bar__pill-label">调用</span>
        <span class="stats-bar__pill-value tabular-nums">{{ callCountText }}</span>
      </span>
      <span class="stats-bar__breakdown tabular-nums">{{ statusBreakdown }}</span>
      <span
        v-if="warningsCount > 0"
        class="stats-bar__warnings"
        :title="warningTitleText"
      >
        <svg
          width="12"
          height="12"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
          focusable="false"
        >
          <path d="M12 3l9.5 17h-19z" />
          <path d="M12 9v5" />
          <path d="M12 17h.01" />
        </svg>
        {{ warningsCount }} 条数据告警
      </span>
    </div>
  </header>
</template>

<style scoped>
.stats-bar {
  position: sticky;
  top: 0;
  z-index: var(--z-sticky);
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px 20px 12px;
  background-color: rgba(255, 255, 255, 0.92);
  backdrop-filter: blur(8px);
  border-bottom: var(--border-width) solid var(--color-divider);
}

.stats-bar__row {
  display: flex;
  align-items: center;
  min-width: 0;
}

.stats-bar__row--top {
  gap: var(--space-2);
}

.stats-bar__row--stats {
  flex-wrap: wrap;
  gap: 6px 8px;
}

.stats-bar__title {
  margin: 0;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-semibold);
  letter-spacing: -0.01em;
  line-height: 1.4;
  color: var(--color-text-primary);
}

.stats-bar__status {
  flex: 0 0 auto;
}

.stats-bar__actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-left: auto;
  flex: 0 0 auto;
}

.stats-bar__search {
  position: relative;
  display: flex;
  align-items: center;
  width: 232px;
  max-width: 100%;
}

.stats-bar__search-icon {
  position: absolute;
  left: 10px;
  color: var(--color-text-tertiary);
  pointer-events: none;
}

.stats-bar__search-input {
  width: 100%;
  height: 32px;
  padding: 0 30px 0 32px;
  font-size: var(--font-size-sm);
  color: var(--color-text-primary);
  background-color: var(--color-bg);
  border: var(--border-width) solid var(--color-border-strong);
  border-radius: 10px;
  transition: border-color var(--transition-fast), box-shadow var(--transition-fast);
}

.stats-bar__search-input::placeholder {
  color: var(--color-text-tertiary);
}

.stats-bar__search-input:hover {
  border-color: #c3c8d1;
}

.stats-bar__search-input:focus {
  outline: none;
  border-color: var(--color-accent);
  box-shadow: 0 0 0 3px rgba(69, 108, 226, 0.14);
}

.stats-bar__search-input::-webkit-search-cancel-button {
  display: none;
}

.stats-bar__search-clear {
  position: absolute;
  right: 6px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  padding: 0;
  color: var(--color-text-tertiary);
  background-color: transparent;
  border: none;
  border-radius: 50%;
  transition: background-color var(--transition-fast), color var(--transition-fast);
}

.stats-bar__search-clear:hover {
  color: var(--color-text-primary);
  background-color: var(--color-bg-hover);
}

.stats-bar__detail-toggle {
  height: 32px;
  padding: 0 12px;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-secondary);
  background-color: var(--color-bg);
  border: var(--border-width) solid var(--color-border-strong);
  border-radius: 10px;
  white-space: nowrap;
  transition: background-color var(--transition-fast), border-color var(--transition-fast),
    color var(--transition-fast);
}

.stats-bar__detail-toggle:hover {
  color: var(--color-text-primary);
  background-color: var(--color-bg-subtle);
}

.stats-bar__detail-toggle.is-open {
  color: var(--color-accent-text);
  background-color: var(--color-accent-soft);
  border-color: var(--color-accent-border);
}

.stats-bar__pill {
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
  padding: 3px 10px;
  background-color: var(--color-bg-subtle);
  border: var(--border-width) solid transparent;
  border-radius: 8px;
  white-space: nowrap;
}

.stats-bar__pill-label {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.stats-bar__pill-value {
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.stats-bar__breakdown {
  padding-left: 2px;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  white-space: nowrap;
}

.stats-bar__warnings {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 10px;
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  color: var(--color-warning-text);
  background-color: var(--color-warning-bg);
  border: var(--border-width) solid transparent;
  border-radius: 8px;
  white-space: nowrap;
}
</style>
