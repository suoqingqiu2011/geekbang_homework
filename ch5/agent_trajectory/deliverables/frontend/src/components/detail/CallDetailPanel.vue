<script setup>
/**
 * 调用详情面板：头部 + 标签栏 + 概述/预览/原始内容三个标签页；未选中时显示占位态。
 * 依据：design/05-frontend-design.md §4.11、§7、§8.2、§9.1。
 * 说明：activeTab 为局部状态，切换调用时保持当前标签页，不因 call 变化重置。
 */
import { computed, ref } from 'vue'
import TypeIcon from '@/components/common/TypeIcon.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import DetailTabs from '@/components/detail/DetailTabs.vue'
import OverviewTab from '@/components/detail/OverviewTab.vue'
import PreviewTab from '@/components/detail/PreviewTab.vue'
import RawTab from '@/components/detail/RawTab.vue'

const props = defineProps({
  call: {
    type: Object,
    default: null,
  },
  parent: {
    type: Object,
    default: null,
  },
  children: {
    type: Array,
    default: () => [],
  },
})

const emit = defineEmits(['select', 'close'])

const tabs = [
  { key: 'overview', label: '概述' },
  { key: 'preview', label: '预览' },
  { key: 'raw', label: '原始内容' },
]

// 当前激活标签页；组件挂载期间不因 call 变化重置
const activeTab = ref('overview')

const VALID_TYPES = ['user', 'llm', 'tool', 'system']

const callType = computed(() => {
  const type = props.call?.type
  return VALID_TYPES.includes(type) ? type : 'system'
})

const displayName = computed(() => {
  const name = props.call?.name
  if (name === null || name === undefined || name === '') return '未命名调用'
  return String(name)
})

const seqSummary = computed(() => {
  const call = props.call
  if (!call) return ''
  const round = call.round === null || call.round === undefined ? '—' : call.round
  const step = call.turn ?? call.seq
  const stepText = step === null || step === undefined ? '—' : step
  return `第 ${round} 轮 · 第 ${stepText} 步`
})

function handleSelect(callId) {
  emit('select', callId)
}
</script>

<template>
  <div class="detail-panel">
    <template v-if="call">
      <div class="detail-panel__sticky">
        <header class="detail-panel__header">
          <div class="detail-panel__title-row">
            <span
              class="detail-panel__type"
              :class="`detail-panel__type--${callType}`"
            >
              <TypeIcon
                :type="callType"
                :size="16"
              />
            </span>
            <span
              class="detail-panel__name"
              :title="displayName"
            >{{ displayName }}</span>
            <button
              type="button"
              class="detail-panel__close"
              aria-label="关闭详情面板"
              @click="emit('close')"
            >
              <svg
                width="16"
                height="16"
                viewBox="0 0 16 16"
                fill="none"
                stroke="currentColor"
                stroke-width="1.6"
                stroke-linecap="round"
                aria-hidden="true"
                focusable="false"
              >
                <path d="M3.5 3.5l9 9M12.5 3.5l-9 9" />
              </svg>
            </button>
          </div>
          <div class="detail-panel__meta">
            <StatusBadge
              :status="call.status || ''"
              scope="call"
            />
            <span class="detail-panel__seq">{{ seqSummary }}</span>
          </div>
        </header>
        <DetailTabs
          v-model="activeTab"
          :tabs="tabs"
        />
      </div>
      <div class="detail-panel__content">
        <div
          v-for="tab in tabs"
          v-show="activeTab === tab.key"
          :id="'detail-panel-' + tab.key"
          :key="tab.key"
          class="detail-panel__panel"
          role="tabpanel"
          :aria-labelledby="'detail-tab-' + tab.key"
        >
          <OverviewTab
            v-if="tab.key === 'overview'"
            :call="call"
            :parent="parent"
            :children="children"
            @select="handleSelect"
          />
          <PreviewTab
            v-else-if="tab.key === 'preview'"
            :preview="call.preview ?? null"
          />
          <RawTab
            v-else
            :raw="call.raw ?? null"
          />
        </div>
      </div>
    </template>
    <div
      v-else
      class="detail-panel__placeholder"
    >
      <svg
        class="detail-panel__placeholder-icon"
        width="40"
        height="40"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="1.5"
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
        focusable="false"
      >
        <rect
          x="3"
          y="4"
          width="18"
          height="16"
          rx="2"
        />
        <path d="M7 9h10M7 13h6" />
      </svg>
      <p class="detail-panel__placeholder-title">
        未选中调用
      </p>
      <p class="detail-panel__placeholder-desc">
        在中间列表或时间概览中选择一条调用查看详情
      </p>
    </div>
  </div>
</template>

<style scoped>
.detail-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  background-color: var(--color-bg);
  color: var(--color-text-primary);
}

.detail-panel__sticky {
  position: sticky;
  top: 0;
  z-index: var(--z-sticky);
  flex-shrink: 0;
  min-width: 0;
  background-color: var(--color-bg);
}

.detail-panel__header {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  min-width: 0;
  padding: 16px 16px 12px;
  border-bottom: none;
}

.detail-panel__title-row {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
}

.detail-panel__type {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: 8px;
  background-color: var(--color-type-system-bg);
}

.detail-panel__type--user {
  background-color: var(--color-type-user-bg);
}

.detail-panel__type--llm {
  background-color: var(--color-type-llm-bg);
}

.detail-panel__type--tool {
  background-color: var(--color-type-tool-bg);
}

.detail-panel__type--system {
  background-color: var(--color-type-system-bg);
}

.detail-panel__name {
  flex: 1 1 auto;
  min-width: 0;
  font-size: var(--font-size-lg);
  line-height: 1.5;
  font-weight: var(--font-weight-semibold);
  letter-spacing: -0.01em;
  color: var(--color-text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.detail-panel__close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 28px;
  height: 28px;
  padding: 0;
  border: none;
  border-radius: 8px;
  background-color: transparent;
  color: var(--color-text-tertiary);
  transition: background-color var(--transition-fast), color var(--transition-fast);
}

.detail-panel__close:hover {
  background-color: var(--color-bg-hover);
  color: var(--color-text-primary);
}

.detail-panel__meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
  min-width: 0;
}

.detail-panel__seq {
  font-size: var(--font-size-xs);
  line-height: 1.4;
  color: var(--color-text-tertiary);
  font-variant-numeric: tabular-nums;
}

.detail-panel__content {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}

.detail-panel__panel {
  flex: 1 1 auto;
  min-width: 0;
  min-height: 0;
  padding: var(--space-4);
  overflow-x: hidden;
  overflow-y: auto;
  overscroll-behavior: contain;
  overflow-wrap: anywhere;
}

.detail-panel__placeholder {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  min-width: 0;
  padding: var(--space-6) var(--space-4);
  text-align: center;
}

.detail-panel__placeholder-icon {
  padding: 10px;
  box-sizing: content-box;
  color: var(--color-text-tertiary);
  background-color: var(--color-bg-subtle);
  border-radius: 14px;
}

.detail-panel__placeholder-title {
  margin: 0;
  font-size: var(--font-size-lg);
  line-height: 1.5;
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.detail-panel__placeholder-desc {
  margin: 0;
  max-width: 240px;
  font-size: var(--font-size-sm);
  line-height: 1.5;
  color: var(--color-text-secondary);
  overflow-wrap: anywhere;
}
</style>
