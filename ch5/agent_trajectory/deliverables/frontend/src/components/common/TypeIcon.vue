<script setup>
/**
 * 类型图标：按调用类型渲染本地内联 SVG（形状 + 类型色双重区分）。
 * 依据：design/05-frontend-design.md §4.2、§7.2、§8.2、§9.1。
 * 安全：仅按枚举映射固定 SVG 路径，不接收任何外部内容。
 */
import { computed } from 'vue'

const props = defineProps({
  type: {
    type: String,
    required: true,
  },
  size: {
    type: Number,
    default: 16,
  },
})

// 合法类型枚举；未知类型安全回退为 system（不抛异常）
const VALID_TYPES = ['user', 'llm', 'tool', 'system']

const resolvedType = computed(() => (VALID_TYPES.includes(props.type) ? props.type : 'system'))
</script>

<template>
  <svg
    class="type-icon"
    :class="`type-icon--${resolvedType}`"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="currentColor"
    aria-hidden="true"
    focusable="false"
  >
    <!-- user：人形（输入） -->
    <template v-if="resolvedType === 'user'">
      <circle
        cx="12"
        cy="8"
        r="4"
      />
      <path d="M4 20c0-3.31 3.58-6 8-6s8 2.69 8 6v1H4z" />
    </template>
    <!-- llm：星形（模型） -->
    <template v-else-if="resolvedType === 'llm'">
      <path d="M12 2l2.59 6.59L21 9.27l-4.91 4.42 1.5 6.51L12 16.77 6.41 20.2l1.5-6.51L3 9.27l6.41-.68z" />
    </template>
    <!-- tool：扳手（工具） -->
    <template v-else-if="resolvedType === 'tool'">
      <path d="M21.71 6.29a5.5 5.5 0 0 1-7.31 7.31l-7.9 7.9a1.5 1.5 0 0 1-2.12-2.12l7.9-7.9a5.5 5.5 0 0 1 7.31-7.31l-3.04 3.04 2.12 2.12 3.04-3.04z" />
    </template>
    <!-- system：齿轮（系统），同时作为未知类型的兜底 -->
    <template v-else>
      <circle
        cx="12"
        cy="12"
        r="3.5"
      />
      <path
        d="M12 2v3M12 19v3M2 12h3M19 12h3M4.93 4.93l2.12 2.12M16.95 16.95l2.12 2.12M19.07 4.93l-2.12 2.12M7.05 16.95l-2.12 2.12"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
      />
    </template>
  </svg>
</template>

<style scoped>
.type-icon {
  display: inline-block;
  flex-shrink: 0;
  vertical-align: middle;
}

.type-icon--user {
  color: var(--color-type-user);
}

.type-icon--llm {
  color: var(--color-type-llm);
}

.type-icon--tool {
  color: var(--color-type-tool);
}

.type-icon--system {
  color: var(--color-type-system);
}
</style>
