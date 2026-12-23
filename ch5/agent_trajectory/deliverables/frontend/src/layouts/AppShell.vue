<script setup>
/**
 * 应用外壳：三栏布局 + 响应式 + 全局状态容器（加载 / 错误 / 空 / 就绪）。
 * 依据：design/05-frontend-design.md §4.3、§8.1、§8.2、§9.2。
 * 说明：默认插槽承载主区内容，并通过作用域插槽参数暴露详情面板切换能力。
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({
  status: {
    type: String,
    required: true,
    validator: (value) => ['loading', 'error', 'empty', 'ready'].includes(value),
  },
  loadError: {
    type: Object,
    default: null,
  },
  validationErrors: {
    type: Array,
    default: () => [],
  },
  validationWarnings: {
    type: Array,
    default: () => [],
  },
})

const emit = defineEmits(['retry', 'openImport'])

const isNarrow = ref(false)
const isMedium = ref(false)
const detailCollapsed = ref(false)
const drawerOpen = ref(false)

let narrowQuery = null
let mediumQuery = null

function syncNarrow(event) {
  isNarrow.value = Boolean(event.matches)
}

function syncMedium(event) {
  isMedium.value = Boolean(event.matches)
}

onMounted(() => {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return
  }
  narrowQuery = window.matchMedia('(max-width: 1023px)')
  mediumQuery = window.matchMedia('(max-width: 1279px)')
  isNarrow.value = Boolean(narrowQuery.matches)
  isMedium.value = Boolean(mediumQuery.matches)
  if (typeof narrowQuery.addEventListener === 'function') {
    narrowQuery.addEventListener('change', syncNarrow)
  }
  if (typeof mediumQuery.addEventListener === 'function') {
    mediumQuery.addEventListener('change', syncMedium)
  }
})

onBeforeUnmount(() => {
  if (narrowQuery && typeof narrowQuery.removeEventListener === 'function') {
    narrowQuery.removeEventListener('change', syncNarrow)
  }
  if (mediumQuery && typeof mediumQuery.removeEventListener === 'function') {
    mediumQuery.removeEventListener('change', syncMedium)
  }
})

watch(isNarrow, (narrow) => {
  if (narrow) {
    drawerOpen.value = false
  }
})

const showDetailToggle = computed(() => isNarrow.value || isMedium.value)

const detailOpen = computed(() =>
  isNarrow.value ? drawerOpen.value : !detailCollapsed.value
)

function toggleDetail() {
  if (isNarrow.value) {
    drawerOpen.value = !drawerOpen.value
  } else {
    detailCollapsed.value = !detailCollapsed.value
  }
}

const shellClasses = computed(() => ({
  'app-shell--detail-collapsed': !isNarrow.value && detailCollapsed.value,
}))

const errorMessage = computed(() => {
  const error = props.loadError
  if (error && typeof error.message === 'string' && error.message) {
    return error.message
  }
  return '加载轨迹数据失败，请稍后重试'
})

const errorCode = computed(() => {
  const error = props.loadError
  return error && typeof error.code === 'string' ? error.code : ''
})
</script>

<template>
  <div
    v-if="status === 'loading'"
    class="app-shell-state"
    aria-busy="true"
  >
    <p class="sr-only">
      正在加载轨迹数据…
    </p>
    <div class="app-shell-skeleton">
      <div class="app-shell-skeleton__col app-shell-skeleton__col--sidebar">
        <div class="skeleton-line skeleton-line--title" />
        <div
          v-for="index in 3"
          :key="index"
          class="skeleton-block"
        />
      </div>
      <div class="app-shell-skeleton__col app-shell-skeleton__col--main">
        <div class="skeleton-pills">
          <div class="skeleton-pill" />
          <div class="skeleton-pill" />
          <div class="skeleton-pill" />
        </div>
        <div class="skeleton-block skeleton-block--overview" />
        <div
          v-for="index in 6"
          :key="index"
          class="skeleton-line"
        />
      </div>
      <div class="app-shell-skeleton__col app-shell-skeleton__col--detail">
        <div class="skeleton-line skeleton-line--title" />
        <div
          v-for="index in 4"
          :key="index"
          class="skeleton-line"
        />
      </div>
    </div>
  </div>

  <div
    v-else-if="status === 'error'"
    class="app-shell-state"
  >
    <section
      class="app-shell-panel"
      role="alert"
    >
      <h1 class="app-shell-panel__title">
        轨迹数据加载失败
      </h1>
      <p class="app-shell-panel__message">
        {{ errorMessage }}<span
          v-if="errorCode"
          class="app-shell-panel__code"
        >（{{ errorCode }}）</span>
      </p>
      <div
        v-if="validationErrors.length > 0"
        class="app-shell-panel__errors"
      >
        <p class="app-shell-panel__subtitle">
          数据校验失败（{{ validationErrors.length }} 项）
        </p>
        <ul class="app-shell-panel__list">
          <li
            v-for="(issue, index) in validationErrors"
            :key="index"
          >
            {{ issue.path }}: {{ issue.message }}
          </li>
        </ul>
      </div>
      <div
        v-if="validationWarnings.length > 0"
        class="app-shell-panel__warnings"
      >
        <p class="app-shell-panel__subtitle">
          数据告警（{{ validationWarnings.length }} 项）
        </p>
        <ul class="app-shell-panel__list">
          <li
            v-for="(issue, index) in validationWarnings"
            :key="index"
          >
            {{ issue.path }}: {{ issue.message }}
          </li>
        </ul>
      </div>
      <button
        type="button"
        class="app-shell-panel__button"
        @click="emit('retry')"
      >
        重试
      </button>
    </section>
  </div>

  <div
    v-else-if="status === 'empty'"
    class="app-shell-state"
  >
    <section class="app-shell-panel">
      <h1 class="app-shell-panel__title">
        暂无可用会话
      </h1>
      <p class="app-shell-panel__message">
        可导入本地轨迹 JSON 开始分析。
      </p>
      <slot name="empty-action">
        <button
          type="button"
          class="app-shell-panel__button"
          @click="emit('openImport')"
        >
          导入轨迹
        </button>
      </slot>
    </section>
  </div>

  <div
    v-else
    class="app-shell"
    :class="shellClasses"
  >
    <aside
      class="app-shell__sidebar"
      aria-label="侧边栏"
    >
      <slot name="sidebar" />
    </aside>

    <main
      class="app-shell__main"
      aria-label="轨迹时间轴"
    >
      <slot
        :toggle-detail="toggleDetail"
        :detail-collapsed="detailCollapsed"
        :show-detail-toggle="showDetailToggle"
        :detail-open="detailOpen"
      >
        <slot />
      </slot>
    </main>

    <aside
      v-if="!isNarrow"
      class="app-shell__detail"
      aria-label="调用详情"
    >
      <slot name="detail" />
    </aside>

    <template v-if="isNarrow && drawerOpen">
      <div
        class="app-shell__drawer-overlay"
        @click="drawerOpen = false"
      />
      <aside
        class="app-shell__drawer"
        aria-label="调用详情"
      >
        <slot name="detail" />
      </aside>
    </template>
  </div>
</template>

<style scoped>
.app-shell {
  display: grid;
  grid-template-columns: var(--layout-sidebar-width) minmax(0, 1fr) var(--layout-detail-width);
  height: 100vh;
  overflow: hidden;
  background-color: var(--color-bg-subtle);
  color: var(--color-text-primary);
}

.app-shell--detail-collapsed {
  grid-template-columns: var(--layout-sidebar-width) minmax(0, 1fr);
}

.app-shell__sidebar,
.app-shell__main,
.app-shell__detail {
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.app-shell__sidebar {
  background-color: var(--color-bg-subtle);
}

.app-shell__main {
  overflow-x: auto;
  background-color: var(--color-bg);
  border-left: var(--border-width) solid var(--color-border-subtle);
}

.app-shell__detail {
  background-color: var(--color-bg);
  border-left: var(--border-width) solid var(--color-border);
}

/* 1024–1279px：左右栏收窄，三栏保持 */
@media (max-width: 1279px) {
  .app-shell {
    grid-template-columns: var(--layout-sidebar-width-md) minmax(0, 1fr) var(--layout-detail-width-md);
  }

  .app-shell--detail-collapsed {
    grid-template-columns: var(--layout-sidebar-width-md) minmax(0, 1fr);
  }
}

/* <1024px：主区 + 侧栏两列，详情以右侧抽屉呈现 */
@media (max-width: 1023px) {
  .app-shell {
    grid-template-columns: var(--layout-sidebar-width-sm) minmax(0, 1fr);
  }

  .app-shell__detail {
    display: none;
  }
}

.app-shell__drawer-overlay {
  position: fixed;
  inset: 0;
  z-index: calc(var(--z-drawer) - 1);
  background-color: var(--color-bg-overlay);
  backdrop-filter: blur(2px);
}

.app-shell__drawer {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  z-index: var(--z-drawer);
  width: 380px;
  max-width: 92vw;
  overflow-y: auto;
  overscroll-behavior: contain;
  background-color: var(--color-bg);
  border-left: var(--border-width) solid var(--color-border);
  border-radius: var(--radius-xl) 0 0 var(--radius-xl);
  box-shadow: var(--shadow-md);
}

/* ===== 全局状态容器（加载 / 错误 / 空） ===== */
.app-shell-state {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
  padding: var(--space-6);
  background-color: var(--color-bg-subtle);
  color: var(--color-text-primary);
}

.app-shell-panel {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  width: min(560px, 100%);
  padding: var(--space-6);
  background-color: var(--color-bg);
  border: var(--border-width) solid var(--color-border-subtle);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-card);
}

.app-shell-panel__title {
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-semibold);
  letter-spacing: -0.01em;
}

.app-shell-panel__message {
  font-size: var(--font-size-md);
  color: var(--color-text-secondary);
  overflow-wrap: anywhere;
}

.app-shell-panel__code {
  font-family: var(--font-mono);
  font-size: var(--font-size-sm);
  color: var(--color-text-tertiary);
}

.app-shell-panel__subtitle {
  margin-bottom: var(--space-1);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-secondary);
}

.app-shell-panel__list {
  max-height: 180px;
  overflow-y: auto;
  padding: var(--space-2) var(--space-3);
  font-family: var(--font-mono);
  font-size: var(--font-size-sm);
  line-height: 1.6;
  color: var(--color-status-error-text);
  background-color: var(--color-status-error-bg);
  border-radius: var(--radius-md);
  overflow-wrap: anywhere;
}

.app-shell-panel__warnings .app-shell-panel__list {
  color: var(--color-warning-text);
  background-color: var(--color-warning-bg);
}

.app-shell-panel__button {
  align-self: flex-start;
  min-height: 36px;
  padding: 0 var(--space-4);
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-inverse);
  background-color: var(--color-accent);
  border: var(--border-width) solid var(--color-accent);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-sm);
  transition: background-color var(--transition-fast), border-color var(--transition-fast);
}

.app-shell-panel__button:hover {
  background-color: var(--color-accent-hover);
  border-color: var(--color-accent-hover);
}

/* ===== 加载骨架 ===== */
.app-shell-skeleton {
  display: grid;
  grid-template-columns: var(--layout-sidebar-width) minmax(0, 1fr) var(--layout-detail-width);
  width: 100%;
  height: calc(100vh - 2 * var(--space-6));
  overflow: hidden;
  background-color: var(--color-bg);
  border: var(--border-width) solid var(--color-border-subtle);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-card);
}

.app-shell-skeleton__col {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-4);
  min-width: 0;
}

.app-shell-skeleton__col--sidebar {
  background-color: var(--color-bg-subtle);
  border-right: var(--border-width) solid var(--color-border-subtle);
}

.app-shell-skeleton__col--detail {
  border-left: var(--border-width) solid var(--color-border-subtle);
}

.skeleton-line,
.skeleton-block,
.skeleton-pill {
  background-color: #edf0f3;
  border-radius: var(--radius-md);
  animation: shell-pulse 1.4s ease-in-out infinite;
}

@keyframes shell-pulse {
  0%,
  100% {
    opacity: 1;
  }

  50% {
    opacity: 0.55;
  }
}

.skeleton-line {
  height: 12px;
}

.skeleton-line--title {
  width: 60%;
  height: 16px;
}

.skeleton-block {
  height: 56px;
  border-radius: var(--radius-lg);
}

.skeleton-block--overview {
  height: 84px;
  border-radius: var(--radius-lg);
}

.skeleton-pills {
  display: flex;
  gap: var(--space-2);
}

.skeleton-pill {
  width: 96px;
  height: 28px;
  border-radius: var(--radius-pill);
}

@media (max-width: 1023px) {
  .app-shell-skeleton {
    grid-template-columns: var(--layout-sidebar-width-sm) minmax(0, 1fr);
  }

  .app-shell-skeleton__col--detail {
    display: none;
  }
}
</style>
