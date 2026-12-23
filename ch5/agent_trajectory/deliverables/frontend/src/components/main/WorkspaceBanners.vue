<script setup>
/**
 * 工作台顶部提示条：刷新失败错误条（可重试）与操作轻提示 toast。
 * 依据：design/05-frontend-design.md §4.4、§6.8。
 */
defineProps({
  // 归一化后的加载错误 { status, code, message, details }；无错误为 null
  loadError: {
    type: Object,
    default: null,
  },
  // 是否已有可展示的数据集（有旧数据时才显示刷新失败错误条）
  hasDataset: {
    type: Boolean,
    default: false,
  },
  // 轻提示 { type, message }；无提示为 null
  toast: {
    type: Object,
    default: null,
  },
})

const emit = defineEmits(['retry'])
</script>

<template>
  <div
    v-if="loadError && hasDataset"
    class="workspace-main__error-bar"
    role="alert"
  >
    <span class="workspace-main__error-text">
      刷新轨迹数据失败：{{ loadError.message }}<template v-if="loadError.code">
        （{{ loadError.code }}）
      </template>
    </span>
    <button
      type="button"
      class="workspace-main__retry"
      @click="emit('retry')"
    >
      重试
    </button>
  </div>

  <div
    v-if="toast"
    class="workspace-main__toast"
    :class="`workspace-main__toast--${toast.type}`"
    :role="toast.type === 'error' ? 'alert' : 'status'"
  >
    {{ toast.message }}
  </div>
</template>

<style scoped>
.workspace-main__error-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: 8px 20px;
  font-size: var(--font-size-sm);
  color: var(--color-status-error-text);
  background-color: var(--color-status-error-bg);
  border-bottom: var(--border-width) solid var(--color-border-subtle);
}

.workspace-main__error-text {
  min-width: 0;
  overflow-wrap: anywhere;
}

.workspace-main__retry {
  flex: none;
  min-height: 28px;
  padding: 0 12px;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  color: var(--color-status-error-text);
  background-color: var(--color-bg);
  border: var(--border-width) solid rgba(229, 72, 77, 0.4);
  border-radius: 8px;
  transition: background-color var(--transition-fast);
}

.workspace-main__retry:hover {
  background-color: var(--color-status-error-bg);
}

.workspace-main__toast {
  position: sticky;
  top: var(--space-2);
  z-index: var(--z-toast);
  align-self: center;
  padding: 8px 16px;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-inverse);
  background-color: var(--color-text-primary);
  border-radius: var(--radius-pill);
  box-shadow: var(--shadow-md);
}

.workspace-main__toast--error {
  background-color: var(--color-status-error);
}
</style>
