<script setup>
/**
 * 轮次分组：轮次标题行（第 N 轮 / 主题 / 耗时 / 调用数）+ 轮内调用行列表。
 * 依据：design/05-frontend-design.md §4.8、§7.5、§8.2。
 */
import { computed } from 'vue'
import CallRow from '@/components/main/CallRow.vue'
import { formatDuration } from '@/domain/format.js'

const props = defineProps({
  group: {
    type: Object,
    required: true,
  },
  selectedCallId: {
    type: String,
    default: null,
  },
  collapsedIds: {
    type: Array,
    default: () => [],
  },
  showDate: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['select', 'toggleCollapse'])

const calls = computed(() => {
  const list = props.group && props.group.calls
  return Array.isArray(list) ? list : []
})

const roundNumber = computed(() => {
  const round = props.group && props.group.round
  return round === null || round === undefined ? '—' : round
})

const roundTitle = computed(() => {
  const title = props.group && props.group.title
  return typeof title === 'string' && title.trim() !== '' ? title : ''
})

const headingText = computed(() => {
  const base = `第 ${roundNumber.value} 轮`
  return roundTitle.value ? `${base} · ${roundTitle.value}` : base
})

const roundDurationText = computed(() => {
  const durationMs = props.group ? props.group.roundDurationMs : null
  return formatDuration(durationMs)
})

const callCountText = computed(() => `${calls.value.length} 次调用`)

function childrenOf(call) {
  return call && Array.isArray(call.childrenIds) ? call.childrenIds : []
}

function onSelect(callId) {
  emit('select', callId)
}

function onToggleCollapse(callId) {
  emit('toggleCollapse', callId)
}
</script>

<template>
  <section class="round-group">
    <header class="round-group__header">
      <h2 class="round-group__title">
        {{ headingText }}
      </h2>
      <div class="round-group__meta">
        <span class="round-group__duration tabular-nums">{{ roundDurationText }}</span>
        <span class="round-group__count tabular-nums">{{ callCountText }}</span>
      </div>
    </header>
    <ol
      class="round-group__calls"
      role="list"
    >
      <CallRow
        v-for="call in calls"
        :key="call.id"
        :call="call"
        :selected="call.id === selectedCallId"
        :collapsed="collapsedIds.includes(call.id)"
        :has-children="childrenOf(call).length > 0"
        :child-count="childrenOf(call).length"
        :show-date="showDate"
        @select="onSelect"
        @toggle-collapse="onToggleCollapse"
      />
    </ol>
  </section>
</template>

<style scoped>
.round-group {
  background-color: var(--color-bg);
  border: none;
  border-radius: 0;
  overflow: visible;
}

.round-group__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  padding: 8px 6px 6px;
  background-color: transparent;
  border-bottom: var(--border-width) solid var(--color-divider);
}

.round-group__title {
  margin: 0;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  letter-spacing: 0.02em;
  color: var(--color-text-tertiary);
}

.round-group__meta {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  flex: 0 0 auto;
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  white-space: nowrap;
}

.round-group__calls {
  margin: 0;
  padding: 0;
  list-style: none;
}
</style>
