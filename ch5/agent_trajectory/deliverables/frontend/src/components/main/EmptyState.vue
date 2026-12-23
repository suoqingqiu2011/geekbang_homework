<script setup>
/**
 * 空态：无匹配 / 当前会话无调用 / 无会话三种引导形态。
 * 依据：design/05-frontend-design.md §4.10、§8.2。
 */
import { computed } from 'vue'

const props = defineProps({
  variant: {
    type: String,
    default: 'no-match',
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

const emit = defineEmits(['clearFilters', 'openImport'])

const resolvedVariant = computed(() => {
  const valid = ['no-match', 'no-calls', 'no-sessions']
  return valid.includes(props.variant) ? props.variant : 'no-match'
})

const title = computed(() => {
  if (resolvedVariant.value === 'no-calls') return '当前会话暂无调用'
  if (resolvedVariant.value === 'no-sessions') return '暂无会话'
  return '未找到匹配的调用'
})

const description = computed(() => {
  if (resolvedVariant.value === 'no-calls') return '请选择其他会话或导入新的轨迹数据'
  if (resolvedVariant.value === 'no-sessions') return '可导入本地轨迹 JSON 开始分析'
  return `匹配 ${props.matchedCount} / 共 ${props.totalCount} 条，可调整关键词或清除筛选条件`
})

const actionLabel = computed(() => {
  return resolvedVariant.value === 'no-match' ? '清除筛选' : '导入轨迹'
})

// no-match 与 no-sessions 使用主按钮；no-calls 使用次按钮
const isPrimaryAction = computed(() => resolvedVariant.value !== 'no-calls')

const showIcon = computed(() => resolvedVariant.value === 'no-match')

function onAction() {
  if (resolvedVariant.value === 'no-match') {
    emit('clearFilters')
  } else {
    emit('openImport')
  }
}
</script>

<template>
  <div class="empty-state">
    <svg
      v-if="showIcon"
      class="empty-state__icon"
      width="48"
      height="48"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="1.5"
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
      <path d="M8 11h6" />
    </svg>
    <p class="empty-state__title">
      {{ title }}
    </p>
    <p class="empty-state__desc">
      {{ description }}
    </p>
    <button
      type="button"
      class="empty-state__action"
      :class="isPrimaryAction ? 'empty-state__action--primary' : 'empty-state__action--secondary'"
      @click="onAction"
    >
      {{ actionLabel }}
    </button>
  </div>
</template>

<style scoped>
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-2);
  padding: 48px var(--space-4);
  text-align: center;
}

.empty-state__icon {
  color: #c4c9d1;
}

.empty-state__title {
  margin: 0;
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.empty-state__desc {
  margin: 0;
  max-width: 420px;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  overflow-wrap: anywhere;
}

.empty-state__action {
  min-height: 34px;
  margin-top: 6px;
  padding: 0 16px;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  border-radius: 10px;
  transition: background-color var(--transition-fast), border-color var(--transition-fast),
    color var(--transition-fast), box-shadow var(--transition-fast);
}

.empty-state__action--primary {
  color: var(--color-text-inverse);
  background-color: var(--color-accent);
  border: var(--border-width) solid var(--color-accent);
  box-shadow: var(--shadow-sm);
}

.empty-state__action--primary:hover {
  background-color: var(--color-accent-hover);
  border-color: var(--color-accent-hover);
}

.empty-state__action--secondary {
  color: var(--color-text-primary);
  background-color: var(--color-bg);
  border: var(--border-width) solid var(--color-border-strong);
}

.empty-state__action--secondary:hover {
  color: var(--color-text-primary);
  background-color: var(--color-bg-subtle);
}
</style>
