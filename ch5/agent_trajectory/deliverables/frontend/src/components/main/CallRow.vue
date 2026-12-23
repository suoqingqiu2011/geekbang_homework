<script setup>
/**
 * 调用行：展开箭头、类型图标、信息区（名称/摘要/时间/时长/状态/错误摘要）与甘特条。
 * 依据：design/05-frontend-design.md §4.9、§7.5、§8.2、§9.1。
 * 安全：全部字段以文本插值输出；内联样式仅使用 CallVM 夹紧后的比例数值。
 */
import { computed } from 'vue'
import TypeIcon from '@/components/common/TypeIcon.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import { formatDuration, formatOffset, formatTimestamp } from '@/domain/format.js'

const props = defineProps({
  call: {
    type: Object,
    required: true,
  },
  selected: {
    type: Boolean,
    default: false,
  },
  collapsed: {
    type: Boolean,
    default: false,
  },
  hasChildren: {
    type: Boolean,
    default: false,
  },
  childCount: {
    type: Number,
    default: 0,
  },
  showDate: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['select', 'toggleCollapse'])

const VALID_TYPES = ['user', 'llm', 'tool', 'system']

const resolvedType = computed(() => {
  const type = props.call ? props.call.type : ''
  return VALID_TYPES.includes(type) ? type : 'system'
})

const callName = computed(() => {
  const name = props.call ? props.call.name : ''
  return typeof name === 'string' && name.trim() !== '' ? name : '未命名调用'
})

const callSummary = computed(() => {
  const summary = props.call ? props.call.summary : ''
  return typeof summary === 'string' ? summary : ''
})

const formattedStart = computed(() => formatTimestamp(props.call ? props.call.startAt : null))

// 开始时间：showDate 为真显示 MM-DD HH:mm:ss.SSS，否则 HH:mm:ss.SSS（不显示时区）
const startTimeText = computed(() => {
  const full = formattedStart.value
  if (full === '—') return full
  return props.showDate ? full.slice(5) : full.slice(11)
})

const startTimeTitle = computed(() => {
  const offset = formatOffset(props.call ? props.call.startOffsetMs : null)
  return `${formattedStart.value} · 偏移 ${offset}`
})

const durationText = computed(() => {
  const durationMs = props.call ? props.call.durationMs : null
  if (durationMs === null || durationMs === undefined) return '—'
  return formatDuration(durationMs)
})

const hasError = computed(() => {
  const call = props.call || {}
  return call.hasError === true || call.status === 'error' || call.error != null
})

const isErrorStatus = computed(() => {
  const call = props.call || {}
  return call.status === 'error'
})

const errorMessage = computed(() => {
  const error = props.call ? props.call.error : null
  const message = error && typeof error.message === 'string' ? error.message : ''
  return message.trim() !== '' ? message : '调用失败'
})

const depth = computed(() => {
  const value = props.call ? props.call.depth : 0
  return typeof value === 'number' && Number.isFinite(value) && value > 0 ? value : 0
})

const rowStyle = computed(() => ({
  '--call-depth': depth.value,
  paddingLeft: `calc(var(--space-3) + var(--space-4) * ${depth.value})`,
}))

const toggleLabel = computed(() => {
  const action = props.collapsed ? '展开' : '折叠'
  return `${action} ${callName.value} 的子调用`
})

function isMissingDuration(call) {
  return !call || call.durationMs === null || call.durationMs === undefined
}

/**
 * 将 [0,1] 比例换算为百分比数值；仅保留 4 位小数消除浮点噪声，不改变比例关系。
 * @param {number} ratio
 * @returns {number}
 */
function toPercent(ratio) {
  const value = typeof ratio === 'number' && Number.isFinite(ratio) ? ratio : 0
  const clamped = Math.min(1, Math.max(0, value))
  return Number((clamped * 100).toFixed(4))
}

const barStyle = computed(() => {
  const call = props.call || {}
  const left = `${toPercent(call.offsetRatio)}%`
  if (isMissingDuration(call)) {
    return { left, width: '2px' }
  }
  return { left, width: `max(${toPercent(call.widthRatio)}%, 2px)` }
})

const barClasses = computed(() => [
  `call-row__bar--${resolvedType.value}`,
  {
    'is-error': isErrorStatus.value,
    'is-missing': isMissingDuration(props.call),
  },
])

function onSelect() {
  emit('select', props.call.id)
}

function onToggleCollapse() {
  emit('toggleCollapse', props.call.id)
}
</script>

<template>
  <li
    class="call-row"
    :class="{
      'call-row--selected': selected,
      'call-row--nested': depth > 0,
      'call-row--error': hasError,
    }"
    :style="rowStyle"
    :data-call-id="call.id"
    :data-depth="depth"
    role="listitem"
  >
    <button
      v-if="hasChildren"
      type="button"
      class="call-row__toggle"
      :aria-expanded="collapsed ? 'false' : 'true'"
      :aria-label="toggleLabel"
      @click.stop="onToggleCollapse"
    >
      <svg
        class="call-row__chevron"
        :class="{ 'is-collapsed': collapsed }"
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
        <path d="M6 9l6 6 6-6" />
      </svg>
    </button>
    <span
      v-else
      class="call-row__toggle-placeholder"
      aria-hidden="true"
    />

    <span
      class="call-row__type"
      :class="`call-row__type--${resolvedType}`"
    >
      <TypeIcon
        :type="resolvedType"
        :size="16"
      />
    </span>

    <button
      type="button"
      class="call-row__select"
      :aria-current="selected ? 'true' : undefined"
      @click="onSelect"
    >
      <span class="call-row__info">
        <span class="call-row__main">
          <span
            class="call-row__name"
            :title="callName"
          >
            {{ callName }}
          </span>
          <span
            v-if="hasChildren"
            class="call-row__child-badge"
          >
            子 {{ childCount }}
          </span>
          <span
            class="call-row__summary"
            :title="callSummary || undefined"
          >
            {{ callSummary }}
          </span>
          <span
            class="call-row__time tabular-nums"
            :title="startTimeTitle"
          >
            {{ startTimeText }}
          </span>
          <span class="call-row__duration tabular-nums">
            {{ durationText }}
          </span>
          <StatusBadge
            class="call-row__status"
            :status="call.status"
            scope="call"
          />
        </span>
        <span
          v-if="hasError"
          class="call-row__error"
        >
          <svg
            class="call-row__error-icon"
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
          <span
            class="call-row__error-text"
            :title="errorMessage"
          >
            {{ errorMessage }}
          </span>
        </span>
      </span>

      <span class="call-row__gantt">
        <span class="call-row__track">
          <span
            class="call-row__bar"
            :class="barClasses"
            :style="barStyle"
            aria-hidden="true"
          >
            <span
              v-if="isErrorStatus"
              class="call-row__error-dot"
              aria-hidden="true"
            />
          </span>
        </span>
      </span>
    </button>
  </li>
</template>

<style scoped>
.call-row {
  position: relative;
  display: grid;
  grid-template-columns: 18px 26px minmax(0, 1fr);
  align-items: center;
  column-gap: var(--space-2);
  min-height: var(--row-height);
  padding-right: 8px;
  background-color: var(--color-bg);
  border-bottom: var(--border-width) solid var(--color-divider);
  transition: background-color var(--transition-fast);
}

.call-row:hover {
  background-color: #f7f8fa;
}

.call-row--selected,
.call-row--selected:hover {
  background-color: var(--color-bg-selected);
  box-shadow: inset 2px 0 0 var(--color-accent);
}

.call-row--nested::before {
  content: '';
  position: absolute;
  top: 0;
  bottom: 50%;
  left: calc(var(--space-4) * var(--call-depth));
  width: 10px;
  border-left: var(--border-width) solid var(--color-border-strong);
  border-bottom: var(--border-width) solid var(--color-border-strong);
  pointer-events: none;
}

.call-row__toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  padding: 0;
  color: var(--color-text-tertiary);
  background-color: transparent;
  border: none;
  border-radius: 5px;
  transition: background-color var(--transition-fast), color var(--transition-fast);
}

.call-row__toggle:hover {
  color: var(--color-text-primary);
  background-color: var(--color-bg-hover);
}

.call-row__chevron {
  transition: transform var(--transition-fast);
}

.call-row__chevron.is-collapsed {
  transform: rotate(-90deg);
}

.call-row__toggle-placeholder {
  width: 18px;
  height: 18px;
}

.call-row__type {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 22px;
  border-radius: 6px;
  background-color: var(--color-type-system-bg);
}

.call-row__type--user {
  background-color: var(--color-type-user-bg);
}

.call-row__type--llm {
  background-color: var(--color-type-llm-bg);
}

.call-row__type--tool {
  background-color: var(--color-type-tool-bg);
}

.call-row__type--system {
  background-color: var(--color-type-system-bg);
}

.call-row__select {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(var(--layout-gantt-min-width), var(--layout-gantt-width));
  align-items: center;
  column-gap: var(--space-3);
  min-width: 0;
  min-height: var(--row-height);
  padding: 4px 0;
  font: inherit;
  color: inherit;
  text-align: left;
  background-color: transparent;
  border: none;
  cursor: pointer;
}

.call-row__info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.call-row__main {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
}

.call-row__name {
  flex: 0 1 auto;
  min-width: 0;
  max-width: 40%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.call-row--selected .call-row__name {
  font-weight: var(--font-weight-semibold);
}

.call-row__child-badge {
  flex: 0 0 auto;
  padding: 1px 6px;
  font-size: 10px;
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-secondary);
  white-space: nowrap;
  background-color: var(--color-bg-subtle);
  border: none;
  border-radius: var(--radius-pill);
}

.call-row__summary {
  flex: 1 1 0;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.call-row__time {
  flex: 0 0 auto;
  font-family: var(--font-mono);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  white-space: nowrap;
}

.call-row__duration {
  flex: 0 0 auto;
  min-width: 56px;
  font-family: var(--font-mono);
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
  text-align: right;
  white-space: nowrap;
}

.call-row__status {
  flex: 0 0 auto;
}

.call-row__error {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  min-width: 0;
  font-size: var(--font-size-xs);
  color: var(--color-status-error-text);
}

.call-row__error-icon {
  flex: 0 0 auto;
}

.call-row__error-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.call-row__gantt {
  display: flex;
  align-items: center;
  min-width: 0;
}

.call-row__track {
  position: relative;
  width: 100%;
  height: 8px;
  background-color: #eef0f3;
  border-radius: var(--radius-pill);
  overflow: hidden;
}

.call-row__bar {
  position: absolute;
  top: 0;
  bottom: 0;
  display: block;
  border-radius: var(--radius-pill);
  box-sizing: border-box;
}

.call-row__bar--user {
  background-color: var(--color-type-user);
}

.call-row__bar--llm {
  background-color: var(--color-type-llm);
}

.call-row__bar--tool {
  background-color: var(--color-type-tool);
  border: none;
}

.call-row__bar--system {
  background-color: var(--color-type-system);
}

.call-row__bar.is-missing {
  background-color: var(--color-border-strong);
  border: none;
}

.call-row__bar.is-error {
  border: 1.5px solid var(--color-status-error);
}

.call-row__error-dot {
  position: absolute;
  top: 0;
  right: 0;
  width: 5px;
  height: 5px;
  background-color: var(--color-status-error);
  border-radius: 50%;
  box-shadow: 0 0 0 1px var(--color-bg);
}

/* 1024–1279px：中栏收窄，省略摘要并压缩甘特列，避免内容重叠 */
@media (max-width: 1279px) {
  .call-row__select {
    grid-template-columns: minmax(0, 1fr) minmax(140px, 34%);
  }

  .call-row__name {
    max-width: 34%;
  }

  .call-row__summary {
    display: none;
  }
}
</style>
