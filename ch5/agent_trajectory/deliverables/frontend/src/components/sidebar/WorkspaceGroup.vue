<script setup>
/**
 * 工作区分组：可折叠头部（chevron + 名称 + 会话数量徽标）与会话列表。
 * 依据：design/05-frontend-design.md §4.12.2、§8.2。
 */
import { computed } from 'vue'
import SessionItem from './SessionItem.vue'

const IMPORTED_WORKSPACE_ID = '__imported__'

const props = defineProps({
  workspace: {
    type: Object,
    required: true,
  },
  sessions: {
    type: Array,
    default: () => [],
  },
  activeSessionId: {
    type: String,
    default: null,
  },
  collapsed: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['toggle', 'selectSession', 'deleteSession'])

// 导入会话的虚拟分组使用导入图标区分
const isImportedGroup = computed(() => props.workspace.id === IMPORTED_WORKSPACE_ID)

const listId = computed(() => `workspace-list-${props.workspace.id}`)

function handleToggle() {
  emit('toggle', props.workspace.id)
}

function handleSelectSession(sessionId) {
  emit('selectSession', sessionId)
}

function handleDeleteSession(sessionId) {
  emit('deleteSession', sessionId)
}
</script>

<template>
  <section
    class="workspace-group"
    :data-workspace-id="props.workspace.id"
  >
    <button
      type="button"
      class="workspace-group__header"
      :aria-expanded="props.collapsed ? 'false' : 'true'"
      :aria-controls="listId"
      @click="handleToggle"
    >
      <span
        class="workspace-group__chevron"
        :class="{ 'workspace-group__chevron--collapsed': props.collapsed }"
        aria-hidden="true"
      >
        <svg
          width="12"
          height="12"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2.5"
          stroke-linecap="round"
          stroke-linejoin="round"
          focusable="false"
        >
          <path d="M6 9l6 6 6-6" />
        </svg>
      </span>
      <span
        class="workspace-group__icon"
        :class="
          isImportedGroup ? 'workspace-group__icon--imported' : 'workspace-group__icon--workspace'
        "
        aria-hidden="true"
      >
        <svg
          v-if="isImportedGroup"
          width="14"
          height="14"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
          focusable="false"
        >
          <path d="M12 3v10" />
          <path d="M8 9l4 4 4-4" />
          <path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" />
        </svg>
        <svg
          v-else
          width="14"
          height="14"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
          focusable="false"
        >
          <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z" />
        </svg>
      </span>
      <span
        class="workspace-group__name"
        :title="props.workspace.name"
      >{{ props.workspace.name }}</span>
      <span
        class="workspace-group__count"
        :aria-label="`${props.sessions.length} 个会话`"
      >{{ props.sessions.length }}</span>
    </button>

    <ul
      v-show="!props.collapsed"
      :id="listId"
      class="workspace-group__list"
    >
      <SessionItem
        v-for="item in props.sessions"
        :key="item.sessionId"
        :item="item"
        :active="item.sessionId === props.activeSessionId"
        @select="handleSelectSession"
        @delete="handleDeleteSession"
      />
    </ul>
  </section>
</template>

<style scoped>
.workspace-group {
  margin-bottom: 8px;
}

.workspace-group__header {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  min-height: 30px;
  padding: 4px 8px;
  color: var(--color-text-secondary);
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  text-align: left;
  background-color: transparent;
  border: none;
  border-radius: var(--radius-sm);
  transition: background-color var(--transition-fast), color var(--transition-fast);
}

.workspace-group__header:hover {
  color: var(--color-text-primary);
  background-color: var(--color-bg-hover);
}

.workspace-group__chevron {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  color: var(--color-text-tertiary);
  transition: transform var(--transition-fast);
}

.workspace-group__chevron--collapsed {
  transform: rotate(-90deg);
}

.workspace-group__icon {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
}

.workspace-group__icon--imported {
  color: var(--color-accent);
}

.workspace-group__icon--workspace {
  color: var(--color-accent);
}

.workspace-group__name {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.workspace-group__count {
  flex-shrink: 0;
  min-width: 20px;
  height: 18px;
  padding: 0 6px;
  color: var(--color-text-secondary);
  font-size: 10px;
  font-weight: var(--font-weight-semibold);
  font-variant-numeric: tabular-nums;
  line-height: 18px;
  text-align: center;
  background-color: rgba(15, 23, 42, 0.06);
  border-radius: var(--radius-pill);
}

.workspace-group__list {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-top: 2px;
}
</style>
