<script setup>
/**
 * 概述标签页：基础信息、请求计时、父子调用与错误信息警示区块。
 * 依据：design/05-frontend-design.md §4.11.2、§7、§8.2、§9.1。
 * 安全：所有字段一律文本插值输出，不渲染 HTML。
 */
import { computed } from 'vue'
import TypeIcon from '@/components/common/TypeIcon.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import {
  formatDuration,
  formatThroughput,
  formatTimestamp,
  formatToken,
} from '@/domain/format.js'

const props = defineProps({
  call: {
    type: Object,
    required: true,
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

const emit = defineEmits(['select'])

const TYPE_LABELS = {
  user: '输入',
  llm: '模型',
  tool: '工具',
  system: '系统',
}

const NAME_LABELS = {
  llm: '模型',
  tool: '工具',
  user: '名称',
  system: '名称',
}

function isBlank(value) {
  return value === null || value === undefined
}

const sourceMain = computed(() => `请求 #${isBlank(props.call.seq) ? '—' : props.call.seq}`)

const sourceNote = computed(() => {
  const parts = [`第 ${isBlank(props.call.round) ? '—' : props.call.round} 轮`]
  if (!isBlank(props.call.turn)) {
    parts.push(`第 ${props.call.turn} 步`)
  }
  return parts.join(' · ')
})

const tokenTotalText = computed(() => {
  const usage = props.call.tokenUsage
  if (!usage || isBlank(usage.total)) return '—'
  return formatToken(usage.total)
})

const tokenDetailText = computed(() => {
  const usage = props.call.tokenUsage
  if (!usage) return ''
  const parts = []
  if (typeof usage.input === 'number' && Number.isFinite(usage.input)) {
    parts.push(`输入 ${formatToken(usage.input)}`)
  }
  if (typeof usage.output === 'number' && Number.isFinite(usage.output)) {
    parts.push(`输出 ${formatToken(usage.output)}`)
  }
  return parts.join(' · ')
})

const typeLabel = computed(() => {
  const type = props.call.type
  if (type && Object.prototype.hasOwnProperty.call(TYPE_LABELS, type)) {
    return TYPE_LABELS[type]
  }
  return type || '—'
})

const nameLabel = computed(() => {
  const type = props.call.type
  if (type && Object.prototype.hasOwnProperty.call(NAME_LABELS, type)) {
    return NAME_LABELS[type]
  }
  return '名称'
})

const nameText = computed(() => {
  const name = props.call.name
  if (isBlank(name) || name === '') return '—'
  return String(name)
})

// 请求计时五项：timing 为空时后三项由格式化函数返回 '—'
const timingText = computed(() => {
  const timing = props.call.timing ?? null
  return {
    startAt: formatTimestamp(props.call.startAt),
    duration: formatDuration(props.call.durationMs),
    ttft: formatDuration(timing?.timeToFirstTokenMs),
    generation: formatDuration(timing?.generationMs),
    throughput: formatThroughput(timing?.throughputTokPerSec),
  }
})

const parentCall = computed(() => props.parent ?? null)

const childCalls = computed(() => (Array.isArray(props.children) ? props.children : []))

function displayCallName(call) {
  if (!call || isBlank(call.name) || call.name === '') return '未命名调用'
  return String(call.name)
}

function displayCallSeq(call) {
  const seq = call?.seq
  return isBlank(seq) ? '#—' : `#${seq}`
}

const showError = computed(
  () => Boolean(props.call.hasError || props.call.status === 'error' || props.call.error)
)

const errorInfo = computed(() => {
  const err = props.call.error
  if (isBlank(err)) return null
  if (typeof err === 'string') {
    return { code: '', message: err || '未知错误', detail: '' }
  }
  const code = typeof err.code === 'string' ? err.code : ''
  const message = typeof err.message === 'string' && err.message !== '' ? err.message : '未知错误'
  const detail = typeof err.detail === 'string' ? err.detail : ''
  return { code, message, detail }
})
</script>

<template>
  <div class="overview-tab">
    <section class="overview-section">
      <h3 class="overview-section__title">
        基础信息
      </h3>
      <dl class="overview-grid">
        <div class="overview-row">
          <dt class="overview-row__label">
            来源
          </dt>
          <dd class="overview-row__value">
            <span class="overview-row__main">{{ sourceMain }}</span>
            <span class="overview-row__note">{{ sourceNote }}</span>
          </dd>
        </div>
        <div class="overview-row">
          <dt class="overview-row__label">
            状态
          </dt>
          <dd class="overview-row__value">
            <StatusBadge
              :status="call.status || ''"
              scope="call"
            />
          </dd>
        </div>
        <div class="overview-row">
          <dt class="overview-row__label">
            Token
          </dt>
          <dd class="overview-row__value">
            <span class="overview-row__main overview-mono">{{ tokenTotalText }}</span>
            <span
              v-if="tokenDetailText"
              class="overview-row__note"
            >{{ tokenDetailText }}</span>
          </dd>
        </div>
        <div class="overview-row">
          <dt class="overview-row__label">
            类型
          </dt>
          <dd class="overview-row__value">
            <span class="overview-type">
              <TypeIcon
                :type="call.type || 'system'"
                :size="16"
              />
              <span class="overview-type__label">{{ typeLabel }}</span>
            </span>
          </dd>
        </div>
        <div class="overview-row">
          <dt class="overview-row__label">
            {{ nameLabel }}
          </dt>
          <dd class="overview-row__value">
            <span class="overview-row__main">{{ nameText }}</span>
          </dd>
        </div>
      </dl>
    </section>

    <section class="overview-section">
      <h3 class="overview-section__title">
        请求计时
      </h3>
      <dl class="overview-grid">
        <div class="overview-row">
          <dt class="overview-row__label">
            开始时间
          </dt>
          <dd class="overview-row__value">
            <span class="overview-mono">{{ timingText.startAt }}</span>
          </dd>
        </div>
        <div class="overview-row">
          <dt class="overview-row__label">
            总时长
          </dt>
          <dd class="overview-row__value">
            <span class="overview-mono">{{ timingText.duration }}</span>
          </dd>
        </div>
        <div class="overview-row">
          <dt class="overview-row__label">
            首 token 延迟
          </dt>
          <dd class="overview-row__value">
            <span class="overview-mono">{{ timingText.ttft }}</span>
          </dd>
        </div>
        <div class="overview-row">
          <dt class="overview-row__label">
            生成耗时
          </dt>
          <dd class="overview-row__value">
            <span class="overview-mono">{{ timingText.generation }}</span>
          </dd>
        </div>
        <div class="overview-row">
          <dt class="overview-row__label">
            吞吐量
          </dt>
          <dd class="overview-row__value">
            <span class="overview-mono">{{ timingText.throughput }}</span>
          </dd>
        </div>
      </dl>
    </section>

    <section class="overview-section">
      <h3 class="overview-section__title">
        父子调用
      </h3>
      <dl class="overview-grid">
        <div class="overview-row">
          <dt class="overview-row__label">
            父调用
          </dt>
          <dd class="overview-row__value">
            <button
              v-if="parentCall"
              type="button"
              class="overview-link overview-link--parent"
              @click="emit('select', parentCall.id)"
            >
              <TypeIcon
                :type="parentCall.type || 'system'"
                :size="14"
              />
              <span class="overview-link__name">{{ displayCallName(parentCall) }}</span>
              <span class="overview-link__seq">{{ displayCallSeq(parentCall) }}</span>
            </button>
            <span
              v-else
              class="overview-row__empty"
            >—</span>
          </dd>
        </div>
        <div class="overview-row">
          <dt class="overview-row__label">
            子调用
          </dt>
          <dd class="overview-row__value">
            <ul
              v-if="childCalls.length > 0"
              class="overview-children"
            >
              <li
                v-for="child in childCalls"
                :key="child.id"
                class="overview-children__item"
              >
                <button
                  type="button"
                  class="overview-link overview-link--child"
                  @click="emit('select', child.id)"
                >
                  <TypeIcon
                    :type="child.type || 'system'"
                    :size="14"
                  />
                  <span class="overview-link__name">{{ displayCallName(child) }}</span>
                  <StatusBadge
                    :status="child.status || ''"
                    scope="call"
                  />
                  <span class="overview-link__seq">{{ displayCallSeq(child) }}</span>
                </button>
              </li>
            </ul>
            <span
              v-else
              class="overview-row__empty"
            >无子调用</span>
          </dd>
        </div>
      </dl>
    </section>

    <section
      v-if="showError"
      class="overview-error"
      role="alert"
      aria-label="错误信息"
    >
      <h3 class="overview-error__title">
        错误信息
      </h3>
      <template v-if="errorInfo">
        <div
          v-if="errorInfo.code"
          class="overview-error__row"
        >
          <span class="overview-error__label">错误码</span>
          <span class="overview-error__value">{{ errorInfo.code }}</span>
        </div>
        <div class="overview-error__row">
          <span class="overview-error__label">消息</span>
          <span class="overview-error__value">{{ errorInfo.message }}</span>
        </div>
        <div
          v-if="errorInfo.detail"
          class="overview-error__row"
        >
          <span class="overview-error__label">详情</span>
          <span class="overview-error__value">{{ errorInfo.detail }}</span>
        </div>
      </template>
      <p
        v-else
        class="overview-error__value"
      >
        未知错误
      </p>
    </section>
  </div>
</template>

<style scoped>
.overview-tab {
  display: flex;
  flex-direction: column;
  gap: 18px;
  min-width: 0;
  overflow-wrap: anywhere;
}

.overview-section {
  min-width: 0;
  padding-bottom: 18px;
  border-bottom: var(--border-width) solid var(--color-divider);
}

.overview-section:last-child {
  padding-bottom: 0;
  border-bottom: none;
}

.overview-section__title {
  margin: 0 0 10px;
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  letter-spacing: 0.04em;
  line-height: 1.45;
  color: var(--color-text-tertiary);
}

.overview-grid {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  margin: 0;
}

.overview-row {
  display: grid;
  grid-template-columns: 76px minmax(0, 1fr);
  column-gap: var(--space-2);
  align-items: start;
  min-width: 0;
}

.overview-row__label {
  font-size: var(--font-size-sm);
  line-height: 1.5;
  color: var(--color-text-secondary);
}

.overview-row__value {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  min-width: 0;
  margin: 0;
  font-size: var(--font-size-md);
  line-height: 1.5;
  color: var(--color-text-primary);
  overflow-wrap: anywhere;
}

.overview-row__main {
  min-width: 0;
  overflow-wrap: anywhere;
}

.overview-row__note {
  font-size: var(--font-size-xs);
  line-height: 1.4;
  color: var(--color-text-tertiary);
  overflow-wrap: anywhere;
}

.overview-row__empty {
  color: var(--color-text-tertiary);
}

.overview-mono {
  font-family: var(--font-mono);
  font-size: var(--font-size-sm);
  font-variant-numeric: tabular-nums;
}

.overview-type {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.overview-type__label {
  min-width: 0;
}

.overview-link {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  max-width: 100%;
  min-height: 30px;
  padding: 3px 9px;
  border: var(--border-width) solid var(--color-border);
  border-radius: 8px;
  background-color: var(--color-bg-subtle);
  color: var(--color-accent-text);
  font-size: var(--font-size-sm);
  line-height: 1.45;
  text-align: left;
  overflow-wrap: anywhere;
  transition: background-color var(--transition-fast), border-color var(--transition-fast);
}

.overview-link:hover {
  background-color: var(--color-accent-soft);
  border-color: var(--color-accent-border);
}

.overview-link__name {
  min-width: 0;
  overflow-wrap: anywhere;
}

.overview-link__seq {
  flex-shrink: 0;
  font-family: var(--font-mono);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.overview-children {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.overview-children__item {
  min-width: 0;
}

.overview-error {
  min-width: 0;
  padding: 12px 14px;
  border: var(--border-width) solid rgba(229, 72, 77, 0.25);
  border-left: 3px solid var(--color-status-error);
  border-radius: 10px;
  background-color: var(--color-status-error-bg);
  color: var(--color-status-error-text);
  overflow-wrap: anywhere;
}

.overview-error__title {
  margin: 0 0 var(--space-2);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  line-height: 1.45;
  color: var(--color-status-error-text);
}

.overview-error__row {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr);
  column-gap: var(--space-2);
  align-items: start;
  margin-bottom: var(--space-1);
  min-width: 0;
}

.overview-error__row:last-child {
  margin-bottom: 0;
}

.overview-error__label {
  font-size: var(--font-size-sm);
  line-height: 1.5;
  font-weight: var(--font-weight-medium);
  color: var(--color-status-error-text);
}

.overview-error__value {
  min-width: 0;
  font-size: var(--font-size-sm);
  line-height: 1.5;
  color: var(--color-text-primary);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
}
</style>
