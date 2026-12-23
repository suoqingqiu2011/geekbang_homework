<script setup>
/**
 * 导入弹窗的文件选择区：点击/键盘唤起文件选择、拖拽投放、已选文件信息与格式提示。
 * 依据：design/05-frontend-design.md §4.12.4、§6.6。
 */
import { computed, ref, useId } from 'vue'

const props = defineProps({
  disabled: {
    type: Boolean,
    default: false,
  },
  selectedFile: {
    type: Object,
    default: null,
  },
})

const emit = defineEmits(['select', 'notice'])

const inputId = `import-dialog-file-${useId()}`
const hintId = `import-dialog-hint-${useId()}`

const fileInputRef = ref(null)
const dragging = ref(false)

const fileSizeKb = computed(() => {
  if (!props.selectedFile) return '0.0'
  return (props.selectedFile.size / 1024).toFixed(1)
})

function openFilePicker() {
  if (props.disabled) return
  const input = fileInputRef.value
  if (input && typeof input.click === 'function') {
    input.click()
  }
}

function onFileChange(event) {
  const input = event.target
  const file = input && input.files && input.files[0] ? input.files[0] : null
  if (file) {
    emit('select', file)
  }
}

function onDragEnter(event) {
  if (props.disabled) return
  event.preventDefault()
  dragging.value = true
}

function onDragOver(event) {
  if (props.disabled) return
  event.preventDefault()
  dragging.value = true
}

function onDragLeave(event) {
  event.preventDefault()
  dragging.value = false
}

function onDrop(event) {
  event.preventDefault()
  dragging.value = false
  if (props.disabled) return
  const files = event.dataTransfer && event.dataTransfer.files ? event.dataTransfer.files : null
  if (!files || files.length === 0) return
  emit('select', files[0])
  if (files.length > 1) {
    emit('notice', '仅支持单文件，已取第一个文件')
  }
}
</script>

<template>
  <input
    :id="inputId"
    ref="fileInputRef"
    class="import-dialog__file-input"
    type="file"
    accept=".json,.zip,.jsonl,.jsonl.zstd,application/json"
    :disabled="props.disabled"
    tabindex="-1"
    aria-label="选择 .json、DeepSeek Harness、Pi v3、Qoder 或 Codex 日志文件"
    @change="onFileChange"
  >

  <div
    class="import-dialog__dropzone"
    :class="{
      'import-dialog__dropzone--dragging': dragging,
      'import-dialog__dropzone--disabled': props.disabled,
    }"
    role="button"
    tabindex="0"
    aria-label="拖拽或点击选择 .json、DeepSeek Harness、Pi v3、Qoder 或 Codex 日志文件"
    :aria-describedby="hintId"
    @click="openFilePicker"
    @keydown.enter.prevent="openFilePicker"
    @keydown.space.prevent="openFilePicker"
    @dragenter.prevent="onDragEnter"
    @dragover.prevent="onDragOver"
    @dragleave.prevent="onDragLeave"
    @drop.prevent="onDrop"
  >
    <svg
      class="import-dialog__dropzone-icon"
      width="28"
      height="28"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="1.8"
      stroke-linecap="round"
      stroke-linejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M12 16V4" />
      <path d="M7 9l5-5 5 5" />
      <path d="M4 20h16" />
    </svg>
    <p class="import-dialog__dropzone-text">
      拖拽 <code>.json</code> 或 <code>.zip</code> / <code>.jsonl</code> 文件到此处，或点击选择文件
    </p>
    <p class="import-dialog__dropzone-sub">
      支持单个数据集 JSON、DeepSeek Harness / Pi v3 / Qoder / Codex 会话日志
    </p>
  </div>

  <p
    v-if="props.selectedFile"
    class="import-dialog__file-info"
  >
    <span class="import-dialog__file-label">已选择文件：</span>
    <span
      class="import-dialog__file-name"
      :title="props.selectedFile.name"
    >{{ props.selectedFile.name }}</span>
    <span class="import-dialog__file-size">（{{ fileSizeKb }} KB）</span>
  </p>

  <div
    :id="hintId"
    class="import-dialog__hints"
  >
    <p class="import-dialog__hint">
      支持与 schema v1.0 一致的数据集 JSON（包含
      <code>schemaVersion</code>、<code>workspaces</code>、<code>sessions</code>
      字段），单文件大小不超过 5MB。
    </p>
    <p class="import-dialog__hint">
      一键转换：选择 DeepSeek Harness 导出的 <code>.zip</code>（自动解压并定位日志）或
      <code>.jsonl</code> / <code>.jsonl.zstd</code>，或 Pi v3 / Qoder / Codex 的
      <code>.jsonl</code> 会话日志（跳过解压直接转换），自动映射为 schema v1.0 并导入，日志文件不超过 50MB。
    </p>
    <p class="import-dialog__hint">
      格式文档：<code>docs/trajectory-schema.md</code>（仅提示路径，不会发起网络请求）。
    </p>
  </div>
</template>

<style scoped>
.import-dialog__file-input {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.import-dialog__dropzone {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 26px 16px;
  text-align: center;
  background-color: var(--color-bg-subtle);
  border: 1.5px dashed var(--color-border-strong);
  border-radius: 12px;
  cursor: pointer;
  transition: background-color var(--transition-fast), border-color var(--transition-fast);
}

.import-dialog__dropzone:hover {
  background-color: #f0f3f8;
  border-color: var(--color-accent-border);
}

.import-dialog__dropzone--dragging {
  background-color: var(--color-accent-soft);
  border-color: var(--color-accent);
}

.import-dialog__dropzone--disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.import-dialog__dropzone-icon {
  color: var(--color-accent);
}

.import-dialog__dropzone-text {
  font-size: var(--font-size-md);
  color: var(--color-text-primary);
}

.import-dialog__dropzone-sub {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.import-dialog__file-info {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--space-1);
  padding: 8px 10px;
  font-size: var(--font-size-sm);
  background-color: var(--color-bg-subtle);
  border: var(--border-width) solid var(--color-border-subtle);
  border-radius: 8px;
}

.import-dialog__file-label {
  color: var(--color-text-secondary);
}

.import-dialog__file-name {
  min-width: 0;
  overflow-wrap: anywhere;
  font-family: var(--font-mono);
  color: var(--color-text-primary);
}

.import-dialog__file-size {
  color: var(--color-text-secondary);
  font-variant-numeric: tabular-nums;
}

.import-dialog__hints {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.import-dialog__hint {
  font-size: var(--font-size-sm);
  line-height: 1.55;
  color: var(--color-text-secondary);
  overflow-wrap: anywhere;
}

.import-dialog__hint code {
  padding: 1px 4px;
  font-size: var(--font-size-xs);
  color: var(--color-text-primary);
  background-color: var(--color-bg-hover);
  border-radius: 4px;
}
</style>
