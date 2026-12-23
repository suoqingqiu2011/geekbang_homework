<script setup>
/**
 * 导入轨迹弹窗：拖拽/选择 .json 文件做前端预检，或选择 DeepSeek Harness 日志
 * （.zip / .jsonl / .jsonl.zstd）、Pi v3、Qoder 或 Codex 会话日志（.jsonl）一键转换为
 * schema v1.0 数据集并导入。
 * 依据：design/05-frontend-design.md §4.12.4、§6.6、§8.2、§9.1。
 */
import { computed, ref, watch } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import ImportDropzone from '@/components/sidebar/ImportDropzone.vue'
import ImportResultPanel from '@/components/sidebar/ImportResultPanel.vue'
import { validateTrajectory } from '@/domain/validation.js'

// 与后端 MAX_IMPORT_BYTES 一致：5MB
const MAX_IMPORT_BYTES = 5 * 1024 * 1024
// 与后端 MAX_CONVERT_BYTES 一致：50MB（DSH / Pi / Qoder / Codex 日志包）
const MAX_CONVERT_BYTES = 50 * 1024 * 1024
// 会话日志扩展名（.jsonl 跳过解压直接转换，兼容 DSH、Pi v3、Qoder 与 Codex；.zip 自动解压）
const LOG_EXTENSIONS = ['.zip', '.jsonl', '.jsonl.zstd', '.jsonl.zst']
// 字段级错误明细最多展示条数
const MAX_DISPLAY_ERRORS = 10

function isLogFileName(name) {
  const lower = String(name || '').toLowerCase()
  return LOG_EXTENSIONS.some((ext) => lower.endsWith(ext))
}

const props = defineProps({
  open: {
    type: Boolean,
    default: false,
  },
  importing: {
    type: Boolean,
    default: false,
  },
  // 后端归一化错误 { status, code, message, details }
  error: {
    type: Object,
    default: null,
  },
  // 最近一次成功导入结果（由父组件展示成功提示）
  result: {
    type: Object,
    default: null,
  },
})

const emit = defineEmits(['close', 'import', 'convert'])

const selectedFile = ref(null)
const localErrors = ref([])
const localMessage = ref('')
const validating = ref(false)

// 本地预检错误优先；否则展示后端 error.details
const fieldErrors = computed(() => {
  if (localErrors.value.length > 0) return localErrors.value
  const details = props.error && Array.isArray(props.error.details) ? props.error.details : []
  return details
    .filter((item) => item !== null && typeof item === 'object')
    .map((item) => ({
      path: item.path === null || item.path === undefined ? '' : String(item.path),
      message: item.message === null || item.message === undefined ? '' : String(item.message),
    }))
})

const shownErrors = computed(() => fieldErrors.value.slice(0, MAX_DISPLAY_ERRORS))

const remainingErrorCount = computed(() =>
  Math.max(0, fieldErrors.value.length - MAX_DISPLAY_ERRORS)
)

const backendMessage = computed(() => {
  const err = props.error
  if (!err || typeof err !== 'object' || !err.message) return ''
  const code = err.code ? `[${err.code}] ` : ''
  return `${code}${err.message}`
})

const hasErrors = computed(
  () =>
    Boolean(localMessage.value) || Boolean(backendMessage.value) || shownErrors.value.length > 0
)

const canImport = computed(
  () => selectedFile.value !== null && !props.importing && !validating.value
)

// 已选文件是否为会话日志（DSH、Pi v3、Qoder 或 Codex，走一键转换）
const isLogFile = computed(() => isLogFileName(selectedFile.value?.name))

// 转换成功：后端返回了生成的 schema v1.0 数据集（由父组件通过 result 传入）
const convertDone = computed(
  () =>
    Boolean(props.result) &&
    typeof props.result === 'object' &&
    Boolean(props.result.dataset) &&
    typeof props.result.dataset === 'object'
)

const submitLabel = computed(() => {
  if (props.importing) return isLogFile.value ? '转换中…' : '导入中…'
  return isLogFile.value ? '转换并导入' : '导入'
})

function resetLocalState() {
  selectedFile.value = null
  localErrors.value = []
  localMessage.value = ''
  validating.value = false
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      resetLocalState()
    }
  }
)

function applySelectedFile(file) {
  selectedFile.value = file || null
  localErrors.value = []
  localMessage.value = ''
}

// 拖拽区提示（如拖入多个文件时取第一个）
function onNotice(message) {
  localMessage.value = message
}

function readFileText(file) {
  if (typeof file.text === 'function') {
    return file.text()
  }
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      resolve(typeof reader.result === 'string' ? reader.result : '')
    }
    reader.onerror = () => {
      reject(reader.error || new Error('读取失败'))
    }
    reader.readAsText(file)
  })
}

async function onImportClick() {
  if (props.importing || validating.value) return
  const file = selectedFile.value
  if (!file) return

  localErrors.value = []
  localMessage.value = ''

  const fileName = typeof file.name === 'string' ? file.name : ''
  const lowerName = fileName.toLowerCase()

  // 会话日志（DSH / Pi v3 / Qoder / Codex）：跳过前端 JSON 解析，交给后端一键转换（.jsonl 跳过解压）
  if (isLogFileName(lowerName)) {
    if (typeof file.size === 'number' && file.size > MAX_CONVERT_BYTES) {
      const currentMb = (file.size / (1024 * 1024)).toFixed(1)
      localMessage.value = `文件大小超过 50MB 限制（当前 ${currentMb} MB）`
      return
    }
    emit('convert', file)
    return
  }

  // ① 扩展名校验（不区分大小写）
  if (!lowerName.endsWith('.json')) {
    localMessage.value = '仅支持 .json、.zip、.jsonl 或 .jsonl.zstd 文件'
    return
  }

  // ② 大小校验
  if (typeof file.size === 'number' && file.size > MAX_IMPORT_BYTES) {
    const currentMb = (file.size / (1024 * 1024)).toFixed(1)
    localMessage.value = `文件大小超过 5MB 限制（当前 ${currentMb} MB）`
    return
  }

  // ③ 读取文本并解析 JSON
  validating.value = true
  let parsed
  try {
    const text = await readFileText(file)
    try {
      parsed = JSON.parse(text)
    } catch (parseError) {
      const detail =
        parseError && parseError.message ? parseError.message : '无法解析为 JSON'
      localMessage.value = `JSON 解析失败：${detail}`
      return
    }
  } catch {
    localMessage.value = '文件读取失败，请重新选择文件'
    return
  } finally {
    validating.value = false
  }

  // ④ 结构预检
  let validation
  try {
    validation = validateTrajectory(parsed)
  } catch {
    localMessage.value = '轨迹数据校验失败，请检查文件内容'
    return
  }
  if (validation.errors && validation.errors.length > 0) {
    localErrors.value = validation.errors
    return
  }

  localErrors.value = []
  localMessage.value = ''
  emit('import', parsed)
}

function onCancel() {
  if (props.importing) return
  emit('close')
}

function onClose() {
  if (props.importing) return
  emit('close')
}
</script>

<template>
  <BaseModal
    :open="props.open"
    title="导入轨迹"
    :closable="!props.importing"
    @close="onClose"
  >
    <div class="import-dialog">
      <template v-if="!convertDone">
        <ImportDropzone
          :disabled="props.importing"
          :selected-file="selectedFile"
          @select="applySelectedFile"
          @notice="onNotice"
        />

        <div
          v-if="hasErrors"
          class="import-dialog__errors"
          role="alert"
        >
          <p
            v-if="localMessage"
            class="import-dialog__error-message"
          >
            {{ localMessage }}
          </p>
          <p
            v-if="backendMessage"
            class="import-dialog__error-message"
          >
            {{ backendMessage }}
          </p>
          <ul
            v-if="shownErrors.length > 0"
            class="import-dialog__error-list"
          >
            <li
              v-for="(item, index) in shownErrors"
              :key="index"
              class="import-dialog__error-item"
            >
              {{ item.path }}: {{ item.message }}
            </li>
          </ul>
          <p
            v-if="remainingErrorCount > 0"
            class="import-dialog__error-more"
          >
            另有 {{ remainingErrorCount }} 条错误未显示
          </p>
        </div>
      </template>

      <ImportResultPanel
        v-else
        :result="props.result"
      />
    </div>

    <template #footer>
      <template v-if="convertDone">
        <button
          type="button"
          class="import-dialog__btn import-dialog__btn--primary import-dialog__done"
          @click="onClose"
        >
          完成
        </button>
      </template>
      <template v-else>
        <button
          type="button"
          class="import-dialog__btn import-dialog__cancel"
          :disabled="props.importing"
          @click="onCancel"
        >
          取消
        </button>
        <button
          type="button"
          class="import-dialog__btn import-dialog__btn--primary import-dialog__submit"
          :disabled="!canImport"
          :aria-busy="props.importing ? 'true' : undefined"
          @click="onImportClick"
        >
          {{ submitLabel }}
        </button>
      </template>
    </template>
  </BaseModal>
</template>

<style scoped>
.import-dialog {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.import-dialog__errors {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 12px;
  color: var(--color-status-error-text);
  font-size: var(--font-size-sm);
  background-color: var(--color-status-error-bg);
  border: var(--border-width) solid rgba(229, 72, 77, 0.28);
  border-radius: 10px;
}

.import-dialog__error-message {
  font-weight: var(--font-weight-medium);
  overflow-wrap: anywhere;
}

.import-dialog__error-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.import-dialog__error-item {
  font-family: var(--font-mono);
  font-size: var(--font-size-xs);
  overflow-wrap: anywhere;
}

.import-dialog__error-more {
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
}

.import-dialog__btn {
  min-height: 34px;
  padding: 0 16px;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  border: var(--border-width) solid var(--color-border-strong);
  border-radius: var(--radius-md);
  transition: background-color var(--transition-fast), border-color var(--transition-fast),
    box-shadow var(--transition-fast);
}

.import-dialog__btn:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.import-dialog__cancel {
  color: var(--color-text-primary);
  background-color: var(--color-bg);
}

.import-dialog__cancel:hover:not(:disabled) {
  background-color: var(--color-bg-subtle);
}

.import-dialog__btn--primary {
  color: var(--color-text-inverse);
  background-color: var(--color-accent);
  border-color: var(--color-accent);
  box-shadow: var(--shadow-sm);
}

.import-dialog__btn--primary:hover:not(:disabled) {
  background-color: var(--color-accent-hover);
  border-color: var(--color-accent-hover);
}
</style>
