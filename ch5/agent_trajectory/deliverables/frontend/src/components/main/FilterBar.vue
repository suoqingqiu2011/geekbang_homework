<script setup>
/**
 * 筛选栏：类型 chips、状态 chips、匹配计数与清除筛选。
 * 依据：design/05-frontend-design.md §4.7、§8.2。
 * 语义：chips 为多选（aria-pressed），空数组表示该维度不过滤；点击切换枚举值并发出新数组。
 */
import { computed } from 'vue'

const props = defineProps({
  typeFilters: {
    type: Array,
    default: () => [],
  },
  statusFilters: {
    type: Array,
    default: () => [],
  },
  matchedCount: {
    type: Number,
    default: 0,
  },
  totalCount: {
    type: Number,
    default: 0,
  },
  isFiltered: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['update:typeFilters', 'update:statusFilters', 'clear'])

const TYPE_OPTIONS = [
  { value: 'user', label: '输入' },
  { value: 'llm', label: '模型' },
  { value: 'tool', label: '工具' },
  { value: 'system', label: '系统' },
]

const STATUS_OPTIONS = [
  { value: 'success', label: '已完成' },
  { value: 'error', label: '失败' },
  { value: 'cancelled', label: '已取消' },
  { value: 'running', label: '进行中' },
]

const countText = computed(() => `匹配 ${props.matchedCount} / 共 ${props.totalCount} 条`)

function isTypeActive(value) {
  return Array.isArray(props.typeFilters) && props.typeFilters.includes(value)
}

function isStatusActive(value) {
  return Array.isArray(props.statusFilters) && props.statusFilters.includes(value)
}

function toggleType(value) {
  const current = Array.isArray(props.typeFilters) ? props.typeFilters : []
  const next = current.includes(value)
    ? current.filter((item) => item !== value)
    : [...current, value]
  emit('update:typeFilters', next)
}

function toggleStatus(value) {
  const current = Array.isArray(props.statusFilters) ? props.statusFilters : []
  const next = current.includes(value)
    ? current.filter((item) => item !== value)
    : [...current, value]
  emit('update:statusFilters', next)
}

function onClear() {
  emit('clear')
}
</script>

<template>
  <div class="filter-bar">
    <div
      class="filter-bar__group"
      role="group"
      aria-label="按类型筛选"
    >
      <span class="filter-bar__group-label">类型</span>
      <button
        v-for="option in TYPE_OPTIONS"
        :key="option.value"
        type="button"
        class="filter-chip filter-chip--type"
        :class="[`filter-chip--${option.value}`, { 'is-active': isTypeActive(option.value) }]"
        :aria-pressed="isTypeActive(option.value) ? 'true' : 'false'"
        @click="toggleType(option.value)"
      >
        <span
          class="filter-chip__dot"
          :class="`filter-chip__dot--${option.value}`"
          aria-hidden="true"
        />
        <span class="filter-chip__label">{{ option.label }}</span>
        <svg
          v-if="isTypeActive(option.value)"
          class="filter-chip__check"
          width="11"
          height="11"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="3"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
          focusable="false"
        >
          <path d="M5 12l5 5 9-10" />
        </svg>
      </button>
    </div>

    <div
      class="filter-bar__group"
      role="group"
      aria-label="按状态筛选"
    >
      <span class="filter-bar__group-label">状态</span>
      <button
        v-for="option in STATUS_OPTIONS"
        :key="option.value"
        type="button"
        class="filter-chip filter-chip--status"
        :class="[`filter-chip--${option.value}`, { 'is-active': isStatusActive(option.value) }]"
        :aria-pressed="isStatusActive(option.value) ? 'true' : 'false'"
        @click="toggleStatus(option.value)"
      >
        <span
          class="filter-chip__dot"
          :class="`filter-chip__dot--${option.value}`"
          aria-hidden="true"
        />
        <span class="filter-chip__label">{{ option.label }}</span>
        <svg
          v-if="isStatusActive(option.value)"
          class="filter-chip__check"
          width="11"
          height="11"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="3"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
          focusable="false"
        >
          <path d="M5 12l5 5 9-10" />
        </svg>
      </button>
    </div>

    <div class="filter-bar__tail">
      <span
        class="filter-bar__count tabular-nums"
        aria-live="polite"
      >
        {{ countText }}
      </span>
      <button
        type="button"
        class="filter-bar__clear"
        :disabled="!isFiltered"
        @click="onClear"
      >
        清除筛选
      </button>
    </div>
  </div>
</template>

<style scoped>
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  padding: 8px 20px;
  background-color: var(--color-bg);
  border-bottom: var(--border-width) solid var(--color-divider);
}

.filter-bar__group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.filter-bar__group-label {
  margin-right: 2px;
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.filter-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 28px;
  padding: 0 10px;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-secondary);
  background-color: var(--color-bg);
  border: var(--border-width) solid var(--color-border);
  border-radius: 8px;
  transition: background-color var(--transition-fast), border-color var(--transition-fast),
    color var(--transition-fast);
}

.filter-chip:hover {
  color: var(--color-text-primary);
  background-color: var(--color-bg-subtle);
}

.filter-chip.is-active {
  color: var(--color-accent-text);
  font-weight: var(--font-weight-semibold);
  background-color: var(--color-accent-soft);
  border-color: var(--color-accent-border);
}

.filter-chip__dot {
  flex: 0 0 auto;
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.filter-chip__dot--user {
  background-color: var(--color-type-user);
}

.filter-chip__dot--llm {
  background-color: var(--color-type-llm);
}

.filter-chip__dot--tool {
  background-color: var(--color-type-tool);
}

.filter-chip__dot--system {
  background-color: var(--color-type-system);
}

.filter-chip__dot--success {
  background-color: var(--color-status-success);
}

.filter-chip__dot--error {
  background-color: var(--color-status-error);
}

.filter-chip__dot--cancelled {
  background-color: var(--color-status-cancelled);
}

.filter-chip__dot--running {
  background-color: var(--color-status-running);
}

.filter-chip__check {
  flex: 0 0 auto;
  color: var(--color-accent);
}

.filter-bar__tail {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-left: auto;
}

.filter-bar__count {
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
  white-space: nowrap;
}

.filter-bar__clear {
  min-height: 28px;
  padding: 0 10px;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  background-color: var(--color-bg);
  border: var(--border-width) solid var(--color-border);
  border-radius: 8px;
  white-space: nowrap;
  transition: background-color var(--transition-fast), color var(--transition-fast);
}

.filter-bar__clear:hover:not(:disabled) {
  color: var(--color-text-primary);
  background-color: var(--color-bg-subtle);
}

.filter-bar__clear:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}
</style>
