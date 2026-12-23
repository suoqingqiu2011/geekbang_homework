<script setup>
/**
 * 删除导入会话的二次确认弹窗。
 * 依据：design/05-frontend-design.md §4.12.3、§6.7。
 */
import BaseModal from '@/components/common/BaseModal.vue'

const props = defineProps({
  // 待确认删除的侧边栏会话项；为 null 时弹窗关闭
  session: {
    type: Object,
    default: null,
  },
})

const emit = defineEmits(['cancel', 'confirm'])
</script>

<template>
  <BaseModal
    :open="props.session !== null"
    title="删除导入会话"
    @close="emit('cancel')"
  >
    <template v-if="props.session">
      <p class="workspace-modal__line">
        确认删除导入会话「{{ props.session.title }}」吗？
      </p>
      <p class="workspace-modal__hint">
        该会话及其轨迹将从本地存储移除，此操作不可撤销。
      </p>
    </template>
    <template #footer>
      <button
        type="button"
        class="workspace-modal__button"
        @click="emit('cancel')"
      >
        取消
      </button>
      <button
        type="button"
        class="workspace-modal__button workspace-modal__button--danger"
        @click="emit('confirm')"
      >
        删除
      </button>
    </template>
  </BaseModal>
</template>

<style scoped>
.workspace-modal__line {
  font-size: var(--font-size-md);
  color: var(--color-text-primary);
  overflow-wrap: anywhere;
}

.workspace-modal__hint {
  margin-top: var(--space-2);
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.workspace-modal__button {
  min-height: 34px;
  padding: 0 16px;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  background-color: var(--color-bg);
  border: var(--border-width) solid var(--color-border-strong);
  border-radius: var(--radius-md);
  transition: background-color var(--transition-fast), border-color var(--transition-fast);
}

.workspace-modal__button:hover {
  background-color: var(--color-bg-subtle);
}

.workspace-modal__button--danger {
  color: var(--color-text-inverse);
  background-color: var(--color-status-error);
  border-color: var(--color-status-error);
}

.workspace-modal__button--danger:hover {
  background-color: #cf3a3f;
  border-color: #cf3a3f;
}
</style>
