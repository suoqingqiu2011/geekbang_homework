<script setup>
/**
 * 侧边栏面板：应用标识、导入入口、工作区与会话分组列表、空态。
 * 依据：design/05-frontend-design.md §4.12.1、§8.2。
 */
import { ref } from 'vue'
import WorkspaceGroup from './WorkspaceGroup.vue'

const props = defineProps({
  // WorkspaceGroupVM[]：{ workspace: { id, name }, sessions: SidebarItemVM[] }
  groups: {
    type: Array,
    default: () => [],
  },
  activeSessionId: {
    type: String,
    default: null,
  },
})

const emit = defineEmits(['selectSession', 'openImport', 'deleteSession'])

// 已折叠的工作区 id 列表（默认全部展开）
const collapsedWorkspaceIds = ref([])

function handleToggle(workspaceId) {
  if (collapsedWorkspaceIds.value.includes(workspaceId)) {
    collapsedWorkspaceIds.value = collapsedWorkspaceIds.value.filter((id) => id !== workspaceId)
  } else {
    collapsedWorkspaceIds.value = [...collapsedWorkspaceIds.value, workspaceId]
  }
}

function handleSelectSession(sessionId) {
  emit('selectSession', sessionId)
}

function handleDeleteSession(sessionId) {
  emit('deleteSession', sessionId)
}

function handleOpenImport() {
  emit('openImport')
}
</script>

<template>
  <div class="sidebar-panel">
    <div class="sidebar-panel__brand">
      <svg
        class="sidebar-panel__logo"
        width="24"
        height="24"
        viewBox="0 0 24 24"
        fill="none"
        aria-hidden="true"
        focusable="false"
      >
        <rect
          x="2"
          y="2"
          width="20"
          height="20"
          rx="5"
          fill="currentColor"
        />
        <path
          d="M7 15.5l3.5-4 2.5 2.5L17 9"
          stroke="#FFFFFF"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
      <span
        class="sidebar-panel__product-name"
        title="Agent Trajectory Visualizer"
      >Agent Trajectory Visualizer</span>
    </div>

    <div class="sidebar-panel__actions">
      <button
        type="button"
        class="sidebar-panel__import-btn"
        aria-label="导入轨迹"
        @click="handleOpenImport"
      >
        <svg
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
          <path d="M12 16V4" />
          <path d="M7 9l5-5 5 5" />
          <path d="M4 20h16" />
        </svg>
        <span>导入轨迹</span>
      </button>
    </div>

    <nav
      class="sidebar-panel__nav"
      aria-label="工作区与会话"
    >
      <template v-if="props.groups.length > 0">
        <WorkspaceGroup
          v-for="group in props.groups"
          :key="group.workspace.id"
          :workspace="group.workspace"
          :sessions="group.sessions"
          :active-session-id="props.activeSessionId"
          :collapsed="collapsedWorkspaceIds.includes(group.workspace.id)"
          @toggle="handleToggle"
          @select-session="handleSelectSession"
          @delete-session="handleDeleteSession"
        />
      </template>
      <div
        v-else
        class="sidebar-panel__empty"
      >
        <p class="sidebar-panel__empty-title">
          暂无会话
        </p>
        <p class="sidebar-panel__empty-desc">
          导入轨迹 JSON 文件后，工作区与会话将显示在此处。
        </p>
        <button
          type="button"
          class="sidebar-panel__empty-action"
          @click="handleOpenImport"
        >
          导入轨迹
        </button>
      </div>
    </nav>
  </div>
</template>

<style scoped>
.sidebar-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  color: var(--color-text-primary);
  background-color: var(--color-bg-subtle);
}

.sidebar-panel__brand {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
  padding: 16px 16px 12px;
}

.sidebar-panel__logo {
  flex-shrink: 0;
  color: var(--color-text-primary);
  border-radius: 7px;
  box-shadow: var(--shadow-sm);
}

.sidebar-panel__product-name {
  min-width: 0;
  overflow: hidden;
  font-size: var(--font-size-md);
  font-weight: 700;
  letter-spacing: -0.01em;
  line-height: 1.4;
  white-space: nowrap;
  text-overflow: ellipsis;
  color: var(--color-text-primary);
}

.sidebar-panel__actions {
  flex-shrink: 0;
  padding: 4px 12px 10px;
}

.sidebar-panel__import-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  width: 100%;
  min-height: 38px;
  padding: 0 12px;
  color: var(--color-text-primary);
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
  background-color: var(--color-bg);
  border: var(--border-width) solid var(--color-border);
  border-radius: 12px;
  box-shadow: var(--shadow-sm);
  transition: background-color var(--transition-fast), border-color var(--transition-fast),
    box-shadow var(--transition-fast);
}

.sidebar-panel__import-btn:hover {
  background-color: var(--color-bg);
  border-color: var(--color-border-strong);
  box-shadow: 0 2px 8px rgba(16, 24, 40, 0.07);
}

.sidebar-panel__import-btn svg {
  color: var(--color-text-secondary);
}

.sidebar-panel__nav {
  flex: 1 1 auto;
  min-height: 0;
  padding: 4px 10px 16px;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.sidebar-panel__empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 32px 12px;
  text-align: center;
}

.sidebar-panel__empty-title {
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.sidebar-panel__empty-desc {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  overflow-wrap: anywhere;
}

.sidebar-panel__empty-action {
  min-height: 32px;
  margin-top: var(--space-1);
  padding: 0 14px;
  color: var(--color-accent-text);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  background-color: var(--color-accent-soft);
  border: var(--border-width) solid transparent;
  border-radius: var(--radius-md);
  transition: background-color var(--transition-fast), border-color var(--transition-fast);
}

.sidebar-panel__empty-action:hover {
  background-color: #e2ebff;
  border-color: var(--color-accent-border);
}
</style>
