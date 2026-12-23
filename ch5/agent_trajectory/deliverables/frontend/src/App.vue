<script setup>
/**
 * 根组件：承载 RouterView，并在子组件渲染/生命周期异常时展示降级面板（不白屏）。
 * 依据：design/05-frontend-design.md §6.8、§9.2。
 */
import { onErrorCaptured, ref } from 'vue'
import { RouterView } from 'vue-router'

const renderError = ref(null)

onErrorCaptured((error) => {
  const name = error && error.name ? error.name : 'Error'
  const message = error && error.message ? error.message : String(error ?? '')
  renderError.value = { name, message }
  return false
})

function reloadPage() {
  if (typeof window !== 'undefined') {
    window.location.reload()
  }
}
</script>

<template>
  <div
    v-if="renderError"
    class="app-error-fallback"
    role="alert"
  >
    <h1 class="app-error-fallback__title">
      页面渲染出现异常
    </h1>
    <p class="app-error-fallback__summary">
      {{ renderError.name }}: {{ renderError.message }}
    </p>
    <button
      type="button"
      class="app-error-fallback__button"
      @click="reloadPage"
    >
      重新加载
    </button>
  </div>
  <RouterView v-else />
</template>

<style scoped>
.app-error-fallback {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--space-3);
  max-width: 560px;
  margin: var(--space-8) auto;
  padding: var(--space-6);
  background-color: var(--color-bg);
  border: var(--border-width) solid var(--color-border-subtle);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-card);
}

.app-error-fallback__title {
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-semibold);
  letter-spacing: -0.01em;
  color: var(--color-text-primary);
}

.app-error-fallback__summary {
  font-family: var(--font-mono);
  font-size: var(--font-size-sm);
  color: var(--color-status-error-text);
  overflow-wrap: anywhere;
}

.app-error-fallback__button {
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

.app-error-fallback__button:hover {
  background-color: var(--color-accent-hover);
  border-color: var(--color-accent-hover);
}
</style>
