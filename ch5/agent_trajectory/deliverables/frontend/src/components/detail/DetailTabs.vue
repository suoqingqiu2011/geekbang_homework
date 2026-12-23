<script setup>
/**
 * 详情标签栏：role="tablist" + roving tabindex，支持 ←/→ 循环、Home/End 首尾键盘切换。
 * 依据：design/05-frontend-design.md §4.11.1、§8.2。
 */
import { nextTick } from 'vue'

const props = defineProps({
  modelValue: {
    type: String,
    default: 'overview',
  },
  tabs: {
    type: Array,
    default: () => [],
  },
})

const emit = defineEmits(['update:modelValue'])

// 按标签 key 记录按钮 DOM 引用，供键盘切换后聚焦新激活标签
const tabRefs = new Map()

function setTabRef(key, el) {
  if (el) {
    tabRefs.set(key, el)
  } else {
    tabRefs.delete(key)
  }
}

function activate(key, shouldFocus) {
  emit('update:modelValue', key)
  if (shouldFocus) {
    nextTick(() => {
      const el = tabRefs.get(key)
      if (el && typeof el.focus === 'function') el.focus()
    })
  }
}

function onKeydown(event, index) {
  const count = props.tabs.length
  if (count === 0) return
  let nextIndex = null
  if (event.key === 'ArrowRight') {
    nextIndex = (index + 1) % count
  } else if (event.key === 'ArrowLeft') {
    nextIndex = (index - 1 + count) % count
  } else if (event.key === 'Home') {
    nextIndex = 0
  } else if (event.key === 'End') {
    nextIndex = count - 1
  } else {
    return
  }
  event.preventDefault()
  const nextTab = props.tabs[nextIndex]
  if (!nextTab) return
  activate(nextTab.key, true)
}
</script>

<template>
  <div
    class="detail-tabs"
    role="tablist"
    aria-label="调用详情标签"
  >
    <button
      v-for="(tab, index) in tabs"
      :id="'detail-tab-' + tab.key"
      :key="tab.key"
      :ref="(el) => setTabRef(tab.key, el)"
      type="button"
      role="tab"
      class="detail-tabs__tab"
      :class="{ 'detail-tabs__tab--active': tab.key === modelValue }"
      :aria-selected="tab.key === modelValue ? 'true' : 'false'"
      :aria-controls="'detail-panel-' + tab.key"
      :tabindex="tab.key === modelValue ? 0 : -1"
      @click="activate(tab.key, false)"
      @keydown="onKeydown($event, index)"
    >
      {{ tab.label }}
    </button>
  </div>
</template>

<style scoped>
.detail-tabs {
  display: flex;
  align-items: stretch;
  gap: 4px;
  padding: 0 12px;
  background-color: var(--color-bg);
  border-bottom: var(--border-width) solid var(--color-divider);
}

.detail-tabs__tab {
  position: relative;
  min-height: 38px;
  padding: var(--space-2) 10px;
  border: none;
  border-radius: 8px 8px 0 0;
  background-color: transparent;
  font-size: var(--font-size-md);
  line-height: 1.5;
  font-weight: var(--font-weight-medium);
  color: var(--color-text-secondary);
  white-space: nowrap;
  transition: color var(--transition-fast), background-color var(--transition-fast);
}

.detail-tabs__tab:hover {
  color: var(--color-text-primary);
}

.detail-tabs__tab--active {
  color: var(--color-accent-text);
  font-weight: var(--font-weight-semibold);
}

.detail-tabs__tab--active::after {
  content: '';
  position: absolute;
  left: 8px;
  right: 8px;
  bottom: -1px;
  height: 2px;
  border-radius: 2px;
  background-color: var(--color-accent);
}
</style>
