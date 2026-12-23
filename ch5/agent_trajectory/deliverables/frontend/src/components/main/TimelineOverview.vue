<script setup>
/**
 * 时间概览条：按调用类型分泳道（输入/模型/工具/系统）绘制时间占比色块。
 * 依据：design/05-frontend-design.md §4.6、§7.2、§8.2。
 * 比例：色块位置与宽度仅由 CallVM.offsetRatio / widthRatio 换算，与主列表甘特条共用同一时间刻度。
 * 安全：仅使用夹紧后的数值比例作为内联样式，文本全部插值输出。
 */
import { computed, ref } from 'vue'
import { formatDuration, formatTimestamp } from '@/domain/format.js'

const props = defineProps({
  calls: {
    type: Array,
    default: () => [],
  },
  totalDurationMs: {
    type: Number,
    default: 0,
  },
  selectedCallId: {
    type: String,
    default: null,
  },
})

const emit = defineEmits(['select'])

// 固定泳道顺序：输入 / 模型 / 工具 / 系统
const LANES = [
  { type: 'user', label: '输入' },
  { type: 'llm', label: '模型' },
  { type: 'tool', label: '工具' },
  { type: 'system', label: '系统' },
]

// 当前悬停/聚焦的调用 id（局部状态，不触发 store 变更）
const hoveredCallId = ref(null)

const lanes = computed(() => {
  const list = Array.isArray(props.calls)
    ? props.calls.filter((call) => call && typeof call === 'object')
    : []
  return LANES.map((lane) => ({
    ...lane,
    calls: list.filter((call) => call.type === lane.type),
  })).filter((lane) => lane.calls.length > 0)
})

const hoveredCall = computed(() => {
  if (!hoveredCallId.value) return null
  const list = Array.isArray(props.calls) ? props.calls : []
  return list.find((call) => call && call.id === hoveredCallId.value) || null
})

const overviewLabel = computed(() => `时间概览，总运行时长 ${formatDuration(props.totalDurationMs)}`)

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

function durationLabel(call) {
  if (call.durationMs === null || call.durationMs === undefined) return '时长缺失'
  return formatDuration(call.durationMs)
}

function blockStyle(call) {
  const left = `${toPercent(call.offsetRatio)}%`
  if (call.durationMs === null || call.durationMs === undefined) {
    return { left, width: '2px' }
  }
  return { left, width: `max(${toPercent(call.widthRatio)}%, 2px)` }
}

function blockTitle(call) {
  const summary = call.summary || '无摘要'
  return `${call.name} / ${summary} / ${formatTimestamp(call.startAt)} / ${durationLabel(call)}`
}

function blockAriaLabel(call) {
  const summary = call.summary || '无摘要'
  return `调用 ${call.name}，摘要 ${summary}，开始时间 ${formatTimestamp(call.startAt)}，时长 ${durationLabel(call)}`
}

function isMissing(call) {
  return call.durationMs === null || call.durationMs === undefined
}

function onSelect(callId) {
  emit('select', callId)
}

function onHover(callId) {
  hoveredCallId.value = callId
}

function onLeave() {
  hoveredCallId.value = null
}
</script>

<template>
  <section
    class="timeline"
    :aria-label="overviewLabel"
  >
    <div
      v-for="lane in lanes"
      :key="lane.type"
      class="timeline__lane"
    >
      <span class="timeline__label">
        <span
          class="timeline__dot"
          :class="`timeline__dot--${lane.type}`"
          aria-hidden="true"
        />
        <span class="timeline__label-text">{{ lane.label }}</span>
      </span>
      <div class="timeline__track">
        <button
          v-for="call in lane.calls"
          :key="call.id"
          type="button"
          class="timeline__block"
          :class="[
            `timeline__block--${call.type}`,
            {
              'is-selected': selectedCallId === call.id,
              'is-missing': isMissing(call),
            },
          ]"
          :style="blockStyle(call)"
          :title="blockTitle(call)"
          :aria-label="blockAriaLabel(call)"
          :aria-current="selectedCallId === call.id ? 'true' : undefined"
          @click="onSelect(call.id)"
          @mouseenter="onHover(call.id)"
          @mouseleave="onLeave"
          @focus="onHover(call.id)"
          @blur="onLeave"
        />
      </div>
      <div
        v-if="hoveredCall && hoveredCall.type === lane.type"
        class="timeline__tooltip"
        role="tooltip"
        :style="{ left: `${toPercent(hoveredCall.offsetRatio)}%` }"
      >
        <div class="timeline__tooltip-name">
          {{ hoveredCall.name }}
        </div>
        <div class="timeline__tooltip-summary">
          {{ hoveredCall.summary || '无摘要' }}
        </div>
        <div class="timeline__tooltip-meta tabular-nums">
          <span>{{ formatTimestamp(hoveredCall.startAt) }}</span>
          <span>{{ formatDuration(hoveredCall.durationMs) }}</span>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.timeline {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 10px 14px;
  background-color: var(--color-bg-subtle);
  border: var(--border-width) solid var(--color-border-subtle);
  border-radius: 12px;
}

.timeline__lane {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 22px;
}

.timeline__label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 48px;
  width: 48px;
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
  white-space: nowrap;
}

.timeline__dot {
  flex: 0 0 auto;
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.timeline__dot--user {
  background-color: var(--color-type-user);
}

.timeline__dot--llm {
  background-color: var(--color-type-llm);
}

.timeline__dot--tool {
  background-color: var(--color-type-tool);
}

.timeline__dot--system {
  background-color: var(--color-type-system);
}

.timeline__track {
  position: relative;
  flex: 1 1 auto;
  min-width: 0;
  height: 12px;
  background-color: transparent;
  border-radius: var(--radius-pill);
  overflow: hidden;
}

.timeline__block {
  position: absolute;
  top: 1px;
  bottom: 1px;
  min-width: 2px;
  padding: 0;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  transition: filter var(--transition-fast);
}

.timeline__block:hover {
  filter: brightness(0.92);
}

.timeline__block--user {
  background-color: var(--color-type-user);
}

.timeline__block--llm {
  background-color: var(--color-type-llm);
}

.timeline__block--tool {
  background-color: var(--color-type-tool);
}

.timeline__block--system {
  background-color: var(--color-type-system);
}

.timeline__block.is-missing {
  background-color: var(--color-border-strong);
}

.timeline__block.is-selected {
  outline: 2px solid var(--color-accent);
  outline-offset: 1px;
  box-shadow: inset 0 0 0 1px var(--color-bg);
  z-index: 2;
}

.timeline__tooltip {
  position: absolute;
  top: calc(100% + 6px);
  z-index: var(--z-tooltip);
  display: flex;
  flex-direction: column;
  gap: 2px;
  width: max-content;
  max-width: 260px;
  padding: 10px 12px;
  background-color: var(--color-bg);
  border: var(--border-width) solid var(--color-border);
  border-radius: 10px;
  box-shadow: var(--shadow-md);
  transform: translateX(-50%);
  pointer-events: none;
}

.timeline__tooltip-name {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  overflow-wrap: anywhere;
}

.timeline__tooltip-summary {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
  overflow-wrap: anywhere;
}

.timeline__tooltip-meta {
  display: flex;
  justify-content: space-between;
  gap: var(--space-2);
  font-family: var(--font-mono);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  white-space: nowrap;
}
</style>
