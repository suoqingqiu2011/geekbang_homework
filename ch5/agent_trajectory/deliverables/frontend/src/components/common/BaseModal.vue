<script setup>
/**
 * 基础弹窗：Teleport 到 body、焦点陷阱、ESC/遮罩关闭、滚动锁定、关闭后恢复焦点。
 * 依据：design/05-frontend-design.md §4.2、§8.1、§8.2。
 */
import { nextTick, onBeforeUnmount, ref, useId, watch } from 'vue'

const props = defineProps({
  open: {
    type: Boolean,
    default: false,
  },
  title: {
    type: String,
    default: '',
  },
  closable: {
    type: Boolean,
    default: true,
  },
})

const emit = defineEmits(['close'])

const titleId = `base-modal-title-${useId()}`
const dialogRef = ref(null)

// 可聚焦元素选择器（对话框自身 tabindex="-1"，不参与循环）
const FOCUSABLE_SELECTOR = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])',
].join(', ')

let isActive = false
let previouslyFocused = null
let savedBodyOverflow = ''

function getFocusableElements() {
  const root = dialogRef.value
  if (!root) return []
  return Array.from(root.querySelectorAll(FOCUSABLE_SELECTOR))
}

function focusDialog() {
  const root = dialogRef.value
  if (!root) return
  const focusables = getFocusableElements()
  if (focusables.length > 0) {
    focusables[0].focus()
  } else {
    root.focus()
  }
}

function handleKeydown(event) {
  if (event.key === 'Escape' || event.key === 'Esc') {
    if (props.closable) {
      event.preventDefault()
      emit('close')
    }
    return
  }
  if (event.key !== 'Tab') return
  const focusables = getFocusableElements()
  const root = dialogRef.value
  if (!root) return
  if (focusables.length === 0) {
    event.preventDefault()
    root.focus()
    return
  }
  const first = focusables[0]
  const last = focusables[focusables.length - 1]
  const active = document.activeElement
  if (event.shiftKey) {
    if (active === first || !root.contains(active)) {
      event.preventDefault()
      last.focus()
    }
  } else if (active === last || !root.contains(active)) {
    event.preventDefault()
    first.focus()
  }
}

function activate() {
  if (isActive) return
  isActive = true
  previouslyFocused = document.activeElement instanceof HTMLElement ? document.activeElement : null
  savedBodyOverflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'
  document.addEventListener('keydown', handleKeydown)
  // 等待 v-if 渲染出弹窗 DOM 后再聚焦
  nextTick(() => {
    if (isActive) focusDialog()
  })
}

function deactivate() {
  if (!isActive) return
  isActive = false
  document.removeEventListener('keydown', handleKeydown)
  document.body.style.overflow = savedBodyOverflow
  savedBodyOverflow = ''
  const target = previouslyFocused
  previouslyFocused = null
  if (target && typeof target.focus === 'function' && document.contains(target)) {
    target.focus()
  }
}

function handleOverlayClick(event) {
  if (!props.closable) return
  if (event.target === event.currentTarget) {
    emit('close')
  }
}

function handleClose() {
  if (!props.closable) return
  emit('close')
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      activate()
    } else {
      deactivate()
    }
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  deactivate()
})
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="base-modal__overlay"
      @click="handleOverlayClick"
    >
      <div
        ref="dialogRef"
        class="base-modal"
        role="dialog"
        aria-modal="true"
        :aria-labelledby="titleId"
        tabindex="-1"
      >
        <div class="base-modal__header">
          <h2
            :id="titleId"
            class="base-modal__title"
          >
            {{ title }}
          </h2>
          <button
            v-if="closable"
            type="button"
            class="base-modal__close"
            aria-label="关闭弹窗"
            @click="handleClose"
          >
            <svg
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              aria-hidden="true"
              focusable="false"
            >
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        </div>

        <div class="base-modal__body">
          <slot />
        </div>

        <div
          v-if="$slots.footer"
          class="base-modal__footer"
        >
          <slot name="footer" />
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.base-modal__overlay {
  position: fixed;
  inset: 0;
  z-index: var(--z-modal);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-4);
  background-color: var(--color-bg-overlay);
  backdrop-filter: blur(4px);
}

.base-modal {
  display: flex;
  flex-direction: column;
  width: min(480px, calc(100vw - 2 * var(--space-4)));
  max-height: 85vh;
  overflow: hidden;
  background-color: var(--color-bg);
  border: var(--border-width) solid var(--color-border-subtle);
  border-radius: var(--radius-xl);
  box-shadow: 0 24px 60px rgba(16, 24, 40, 0.18), 0 4px 12px rgba(16, 24, 40, 0.06);
  color: var(--color-text-primary);
}

.base-modal:focus {
  outline: none;
}

.base-modal:focus-visible {
  outline: 2px solid var(--color-focus);
  outline-offset: 2px;
}

.base-modal__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: 18px 20px 10px;
  border-bottom: none;
}

.base-modal__title {
  min-width: 0;
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  letter-spacing: -0.01em;
  line-height: 1.5;
  color: var(--color-text-primary);
  overflow-wrap: anywhere;
}

.base-modal__close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 30px;
  height: 30px;
  padding: 0;
  border: none;
  border-radius: 8px;
  background-color: transparent;
  color: var(--color-text-tertiary);
  transition: background-color var(--transition-fast), color var(--transition-fast);
}

.base-modal__close:hover {
  background-color: var(--color-bg-hover);
  color: var(--color-text-primary);
}

.base-modal__body {
  flex: 1 1 auto;
  min-height: 0;
  padding: 8px 20px 20px;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.base-modal__footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--space-2);
  padding: 12px 20px 16px;
  border-top: var(--border-width) solid var(--color-divider);
}
</style>
