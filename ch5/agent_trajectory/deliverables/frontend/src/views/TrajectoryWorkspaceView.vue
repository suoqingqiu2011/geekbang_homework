<script setup>
/**
 * 主页面：连接 useTrajectoryStore，编排侧边栏 / 主区 / 详情面板 / 弹窗 / 提示与滚动定位。
 * 依据：design/05-frontend-design.md §4.4、§6（§6.1~§6.8）、§8、§9。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import AppShell from '@/layouts/AppShell.vue'
import SidebarPanel from '@/components/sidebar/SidebarPanel.vue'
import ImportDialog from '@/components/sidebar/ImportDialog.vue'
import DeleteSessionModal from '@/components/sidebar/DeleteSessionModal.vue'
import TopStatsBar from '@/components/main/TopStatsBar.vue'
import WorkspaceBanners from '@/components/main/WorkspaceBanners.vue'
import TimelineOverview from '@/components/main/TimelineOverview.vue'
import FilterBar from '@/components/main/FilterBar.vue'
import RoundGroup from '@/components/main/RoundGroup.vue'
import EmptyState from '@/components/main/EmptyState.vue'
import CallDetailPanel from '@/components/detail/CallDetailPanel.vue'
import { useTrajectoryStore } from '@/stores/trajectory.js'

const store = useTrajectoryStore()
const {
  dataset,
  loading,
  loadError,
  validationErrors,
  validationWarnings,
  activeSessionId,
  selectedCallId,
  searchQuery,
  typeFilters,
  statusFilters,
  collapsedIds,
  importing,
  importError,
  lastImportResult,
  sidebarItems,
  activeSession,
  activeSummary,
  callViewModels,
  callGroups,
  visibleCallGroups,
  matchedCount,
  totalCount,
  isFiltered,
  selectedCall,
  selectedParent,
  selectedChildren,
} = storeToRefs(store)

const importDialogOpen = ref(false)
const confirmDeleteSession = ref(null)
const toast = ref(null)
const mainScrollRef = ref(null)
let toastTimer = null

const shellStatus = computed(() => {
  if (!dataset.value && (loading.value || (!loadError.value && validationErrors.value.length === 0))) {
    return 'loading'
  }
  if (!dataset.value && (loadError.value || validationErrors.value.length > 0)) {
    return 'error'
  }
  if (dataset.value && Array.isArray(dataset.value.sessions) && dataset.value.sessions.length === 0) {
    return 'empty'
  }
  return 'ready'
})

const showDate = computed(() => {
  const session = activeSession.value
  if (!session || !Array.isArray(session.calls)) {
    return false
  }
  const dates = new Set()
  for (const call of session.calls) {
    const timestamp = Date.parse(call?.startTime)
    if (!Number.isFinite(timestamp)) {
      continue
    }
    const date = new Date(timestamp)
    dates.add(`${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`)
  }
  return dates.size > 1
})

const hasDataset = computed(() => Boolean(dataset.value))

const warningsTitle = computed(() =>
  validationWarnings.value
    .slice(0, 5)
    .map((issue) => issue.path)
    .filter(Boolean)
    .join('、')
)

function showToast(type, message) {
  toast.value = { type, message }
  if (toastTimer) {
    clearTimeout(toastTimer)
  }
  toastTimer = setTimeout(() => {
    toast.value = null
    toastTimer = null
  }, 3000)
}

function handleRetry() {
  store.fetchDataset()
}

function handleSelectSession(sessionId) {
  store.selectSession(sessionId)
}

function handleSelectCall(callId) {
  store.selectCall(callId)
}

function handleSearch(query) {
  store.setSearchQuery(query)
}

function handleTypeFilters(types) {
  store.setTypeFilters(types)
}

function handleStatusFilters(statuses) {
  store.setStatusFilters(statuses)
}

function handleClearFilters() {
  store.clearFilters()
}

function handleToggleCollapse(callId) {
  store.toggleCollapse(callId)
}

function openImportDialog() {
  store.importError = null
  store.lastImportResult = null
  importDialogOpen.value = true
}

function handleCloseImport() {
  if (store.importing) {
    return
  }
  importDialogOpen.value = false
  store.importError = null
  store.lastImportResult = null
}

async function handleImport(parsedDataset) {
  const result = await store.importDataset(parsedDataset)
  if (!result.success) {
    return
  }
  importDialogOpen.value = false
  const importedTitle = activeSession.value?.title ?? ''
  const suffix = importedTitle ? `，已选中「${importedTitle}」` : ''
  showToast('status', `已导入 ${result.importedCount} 个会话${suffix}`)
}

async function handleConvert(file) {
  const result = await store.convertLogFile(file)
  if (!result.success) {
    return
  }
  const importedTitle = activeSession.value?.title ?? ''
  const suffix = importedTitle ? `，已选中「${importedTitle}」` : ''
  showToast('status', `已转换并导入 ${result.importedCount} 个会话${suffix}`)
}

function findSidebarItem(sessionId) {
  for (const group of sidebarItems.value) {
    const found = group.sessions.find((item) => item.sessionId === sessionId)
    if (found) {
      return found
    }
  }
  return null
}

function handleDeleteRequest(sessionId) {
  const item = findSidebarItem(sessionId)
  if (item) {
    confirmDeleteSession.value = item
  }
}

function handleCancelDelete() {
  confirmDeleteSession.value = null
}

async function handleConfirmDelete() {
  const target = confirmDeleteSession.value
  if (!target) {
    return
  }
  confirmDeleteSession.value = null
  const result = await store.deleteImportedSession(target.sessionId)
  if (result.success) {
    showToast('status', `已删除会话「${target.title}」`)
  } else {
    const message = result.error?.message || '删除会话失败，请稍后重试'
    showToast('error', message)
  }
}

function prefersReducedMotion() {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  )
}

function escapeSelectorValue(value) {
  if (typeof CSS !== 'undefined' && typeof CSS.escape === 'function') {
    return CSS.escape(value)
  }
  return String(value).replace(/["\\]/g, '\\$&')
}

async function scrollToSelectedCall(callId) {
  if (!callId) {
    return
  }
  await nextTick()
  const container = mainScrollRef.value
  if (!container) {
    return
  }
  const row = container.querySelector(`[data-call-id="${escapeSelectorValue(callId)}"]`)
  if (!row || typeof row.scrollIntoView !== 'function') {
    return
  }
  row.scrollIntoView({
    block: 'nearest',
    behavior: prefersReducedMotion() ? 'auto' : 'smooth',
  })
}

watch(selectedCallId, (callId) => {
  scrollToSelectedCall(callId)
})

watch(activeSessionId, async () => {
  await nextTick()
  const mainEl = mainScrollRef.value?.closest('main')
  if (mainEl) {
    mainEl.scrollTop = 0
  }
})

onMounted(() => {
  if (store.dataset === null && !store.loading) {
    store.fetchDataset()
  }
})

onBeforeUnmount(() => {
  if (toastTimer) {
    clearTimeout(toastTimer)
    toastTimer = null
  }
})
</script>

<template>
  <AppShell
    :status="shellStatus"
    :load-error="loadError"
    :validation-errors="validationErrors"
    :validation-warnings="validationWarnings"
    @retry="handleRetry"
    @open-import="openImportDialog"
  >
    <template #sidebar>
      <SidebarPanel
        :groups="sidebarItems"
        :active-session-id="activeSessionId"
        @select-session="handleSelectSession"
        @open-import="openImportDialog"
        @delete-session="handleDeleteRequest"
      />
    </template>

    <template #default="{ toggleDetail, showDetailToggle, detailOpen }">
      <div
        ref="mainScrollRef"
        class="workspace-main"
      >
        <WorkspaceBanners
          :load-error="loadError"
          :has-dataset="hasDataset"
          :toast="toast"
          @retry="handleRetry"
        />

        <TopStatsBar
          :session="activeSession"
          :summary="activeSummary"
          :search-query="searchQuery"
          :warnings-count="validationWarnings.length"
          :warnings-title="warningsTitle"
          :show-detail-toggle="showDetailToggle"
          :detail-open="detailOpen"
          @update:search-query="handleSearch"
          @toggle-detail="toggleDetail"
        />

        <div class="workspace-main__body">
          <TimelineOverview
            v-if="callViewModels.length > 0"
            :calls="callViewModels"
            :total-duration-ms="activeSummary?.totalDurationMs ?? 0"
            :selected-call-id="selectedCallId"
            @select="handleSelectCall"
          />

          <FilterBar
            :type-filters="typeFilters"
            :status-filters="statusFilters"
            :matched-count="matchedCount"
            :total-count="totalCount"
            :is-filtered="isFiltered"
            @update:type-filters="handleTypeFilters"
            @update:status-filters="handleStatusFilters"
            @clear="handleClearFilters"
          />

          <template v-if="callGroups.length > 0">
            <RoundGroup
              v-for="group in visibleCallGroups"
              :key="group.round"
              :group="group"
              :selected-call-id="selectedCallId"
              :collapsed-ids="collapsedIds"
              :show-date="showDate"
              @select="handleSelectCall"
              @toggle-collapse="handleToggleCollapse"
            />
          </template>

          <EmptyState
            v-else-if="isFiltered"
            variant="no-match"
            :matched-count="matchedCount"
            :total-count="totalCount"
            :is-filtered="isFiltered"
            @clear-filters="handleClearFilters"
          />

          <EmptyState
            v-else-if="activeSession"
            variant="no-calls"
            @open-import="openImportDialog"
          />
        </div>
      </div>
    </template>

    <template #detail>
      <CallDetailPanel
        :call="selectedCall"
        :parent="selectedParent"
        :children="selectedChildren"
        @select="handleSelectCall"
        @close="handleSelectCall(null)"
      />
    </template>
  </AppShell>

  <ImportDialog
    :open="importDialogOpen"
    :importing="importing"
    :error="importError"
    :result="lastImportResult"
    @close="handleCloseImport"
    @import="handleImport"
    @convert="handleConvert"
  />

  <DeleteSessionModal
    :session="confirmDeleteSession"
    @cancel="handleCancelDelete"
    @confirm="handleConfirmDelete"
  />
</template>

<style scoped>
.workspace-main {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 100%;
}

.workspace-main__body {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 10px 20px 28px;
  min-width: 0;
}

/* 1024–1279px：三栏并排时保证中栏最小可读宽度，不足时横向滚动而非内容重叠 */
@media (max-width: 1279px) {
  .workspace-main {
    min-width: var(--layout-main-min-width);
  }
}

@media (max-width: 1023px) {
  .workspace-main {
    min-width: var(--layout-main-min-width-narrow);
  }
}
</style>
