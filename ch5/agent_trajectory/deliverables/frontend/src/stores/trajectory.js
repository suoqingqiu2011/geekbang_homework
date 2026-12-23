/**
 * 轨迹工作台全局状态（Pinia）。
 * 依据：design/05-frontend-design.md §3（§3.2 State / §3.3 Getters / §3.4 Actions）。
 * 说明：领域计算统一调用 src/domain/**；组件只读消费 getters 并通过 actions 变更状态。
 */
import { defineStore } from 'pinia'
import * as trajectoryApi from '../api/trajectoryApi.js'
import { loadTrajectory } from '../domain/validation.js'
import { computeSessionSummary } from '../domain/metrics.js'
import { buildCallViewModels } from '../domain/callViewModel.js'
import { filterCalls } from '../domain/filters.js'
import { formatRelativeTime } from '../domain/format.js'

const VALID_TYPES = ['user', 'llm', 'tool', 'system']
const VALID_STATUSES = ['success', 'error', 'cancelled', 'running']
const IMPORTED_WORKSPACE_ID = '__imported__'
const IMPORTED_WORKSPACE_NAME = '本地导入'

/**
 * 归一化 API 错误为 { status, code, message, details } 结构；非归一化错误回退为 UNKNOWN_ERROR。
 * @param {unknown} error
 * @returns {{ status: number, code: string, message: string, details: Array<{ path: string, message: string }> }}
 */
function normalizeApiError(error) {
  if (error && typeof error === 'object' && typeof error.code === 'string' && 'status' in error) {
    return {
      status: typeof error.status === 'number' ? error.status : 0,
      code: error.code,
      message: typeof error.message === 'string' ? error.message : '',
      details: Array.isArray(error.details)
        ? error.details.map((item) => ({
            path: typeof item?.path === 'string' ? item.path : '',
            message: typeof item?.message === 'string' ? item.message : '',
          }))
        : [],
    }
  }
  return { status: 0, code: 'UNKNOWN_ERROR', message: '发生未知错误', details: [] }
}

/**
 * 过滤枚举值：仅保留合法枚举并去重；非数组视为 []。
 * @param {unknown} values
 * @param {string[]} allowed
 * @returns {string[]}
 */
function normalizeEnumFilters(values, allowed) {
  if (!Array.isArray(values)) return []
  const result = []
  for (const value of values) {
    if (typeof value === 'string' && allowed.includes(value) && !result.includes(value)) {
      result.push(value)
    }
  }
  return result
}

/**
 * 归一化导入/转换响应为 lastImportResult 结构（缺省字段安全兜底）。
 * @param {unknown} raw 接口响应体
 * @returns {Object}
 */
function normalizeImportResult(raw) {
  const source = raw && typeof raw === 'object' ? raw : {}
  const importedSessionIds = Array.isArray(source.importedSessionIds)
    ? source.importedSessionIds
    : []
  const importedCount =
    typeof source.importedCount === 'number' && Number.isFinite(source.importedCount)
      ? source.importedCount
      : importedSessionIds.length
  return {
    ...source,
    importId: typeof source.importId === 'string' ? source.importId : '',
    importedCount,
    importedSessionIds,
    importedWorkspaceIds: Array.isArray(source.importedWorkspaceIds)
      ? source.importedWorkspaceIds
      : [],
  }
}

/**
 * 按会话 startTime 倒序比较（无效时间排后）。
 * @param {Object} a
 * @param {Object} b
 * @returns {number}
 */
function compareStartTimeDesc(a, b) {
  const timeA = Date.parse(a?.startTime)
  const timeB = Date.parse(b?.startTime)
  const valueA = Number.isFinite(timeA) ? timeA : -Infinity
  const valueB = Number.isFinite(timeB) ? timeB : -Infinity
  if (valueA === valueB) return 0
  return valueB - valueA
}

/**
 * 构造侧边栏会话项视图模型。
 * @param {Object} session 原始 Session 对象
 * @param {Record<string, Object>} summaryBySession 会话摘要映射
 * @returns {Object} SidebarItemVM
 */
function buildSidebarItem(session, summaryBySession) {
  const summary = summaryBySession[session.id] ?? computeSessionSummary(session)
  return {
    sessionId: session.id,
    workspaceId: session.workspaceId,
    title: session.title,
    roundCount: summary.roundCount,
    callCount: summary.callCount,
    totalDurationMs: summary.totalDurationMs,
    status: session.status,
    startTime: session.startTime,
    relativeTime: formatRelativeTime(session.startTime),
    source: session.source === 'imported' ? 'imported' : 'sample',
  }
}

export const useTrajectoryStore = defineStore('trajectory', {
  state: () => ({
    /** @type {Object | null} 已通过校验的原始数据集（含 API 派生字段 session.source） */
    dataset: null,
    /** @type {Record<string, Object>} 会话摘要映射（key 为 session.id） */
    summaryBySession: {},
    /** @type {boolean} fetchDataset 进行中 */
    loading: false,
    /** @type {{ status: number, code: string, message: string, details: Array<{ path: string, message: string }> } | null} */
    loadError: null,
    /** @type {Array<{ path: string, message: string }>} 阻断级校验错误 */
    validationErrors: [],
    /** @type {Array<{ path: string, message: string }>} 容错级校验告警 */
    validationWarnings: [],
    /** @type {string | null} 当前会话 id */
    activeSessionId: null,
    /** @type {string | null} 当前选中调用 id */
    selectedCallId: null,
    /** @type {string} 搜索关键词（原始输入，不过早 trim） */
    searchQuery: '',
    /** @type {string[]} 选中的调用类型（user/llm/tool/system），空数组表示不过滤 */
    typeFilters: [],
    /** @type {string[]} 选中的调用状态（success/error/cancelled/running），空数组表示不过滤 */
    statusFilters: [],
    /** @type {string[]} 已折叠的父调用 id（默认全部展开） */
    collapsedIds: [],
    /** @type {boolean} 导入请求进行中 */
    importing: false,
    /** @type {{ status: number, code: string, message: string, details: Array<{ path: string, message: string }> } | null} */
    importError: null,
    /** @type {{ importId: string, importedCount: number, importedSessionIds: string[], importedWorkspaceIds: string[] } | null} */
    lastImportResult: null,
  }),

  getters: {
    /** 工作区列表（保持数据集顺序）。 */
    workspaces: (state) => state.dataset?.workspaces ?? [],

    /** 侧边栏分组：非导入会话按工作区分组，导入会话追加到虚拟分组「本地导入」。 */
    sidebarItems() {
      const dataset = this.dataset
      if (!dataset) return []
      const sessions = Array.isArray(dataset.sessions) ? dataset.sessions : []
      const workspaces = Array.isArray(dataset.workspaces) ? dataset.workspaces : []
      const groups = []

      const sampleSessions = sessions.filter((session) => session.source !== 'imported')
      for (const workspace of workspaces) {
        const workspaceSessions = sampleSessions
          .filter((session) => session.workspaceId === workspace.id)
          .sort(compareStartTimeDesc)
        if (workspaceSessions.length === 0) continue
        const items = workspaceSessions.map((session) =>
          buildSidebarItem(session, this.summaryBySession),
        )
        groups.push({
          workspace: { id: workspace.id, name: workspace.name },
          sessions: items,
          sessionCount: items.length,
        })
      }

      const importedSessions = sessions
        .filter((session) => session.source === 'imported')
        .sort(compareStartTimeDesc)
      if (importedSessions.length > 0) {
        const items = importedSessions.map((session) =>
          buildSidebarItem(session, this.summaryBySession),
        )
        groups.push({
          workspace: { id: IMPORTED_WORKSPACE_ID, name: IMPORTED_WORKSPACE_NAME },
          sessions: items,
          sessionCount: items.length,
        })
      }

      return groups
    },

    /** 当前会话对象。 */
    activeSession: (state) =>
      state.dataset?.sessions?.find((session) => session.id === state.activeSessionId) ?? null,

    /** 当前会话摘要。 */
    activeSummary() {
      if (!this.activeSessionId) return null
      const cached = this.summaryBySession[this.activeSessionId]
      if (cached) return cached
      return this.activeSession ? computeSessionSummary(this.activeSession) : null
    },

    /** 当前会话的调用视图模型（按 WP-002 排序）。 */
    callViewModels() {
      return this.activeSession ? buildCallViewModels(this.activeSession) : []
    },

    /** 内部 helper getter：过滤结果，并回填轮次标题。 */
    filterResult() {
      const result = filterCalls(this.callViewModels, {
        query: this.searchQuery,
        types: this.typeFilters,
        statuses: this.statusFilters,
      })
      const rounds = Array.isArray(this.activeSession?.rounds) ? this.activeSession.rounds : []
      const titleByRound = new Map()
      for (const round of rounds) {
        if (!round || typeof round !== 'object') continue
        if (typeof round.title !== 'string' || round.title.trim() === '') continue
        if (!titleByRound.has(round.round)) {
          titleByRound.set(round.round, round.title)
        }
      }
      return {
        ...result,
        groups: result.groups.map((group) => ({
          ...group,
          title: titleByRound.get(group.round) ?? null,
        })),
      }
    },

    /** 过滤后的轮次分组。 */
    callGroups() {
      return this.filterResult.groups
    },

    /** 过滤匹配的调用数（不受折叠影响）。 */
    matchedCount() {
      return this.filterResult.matchedCount
    },

    /** 当前会话调用总数。 */
    totalCount() {
      return this.filterResult.totalCount
    },

    /** 在 callGroups 基础上应用父子折叠：隐藏被折叠祖先的后代并丢弃空分组。 */
    visibleCallGroups() {
      const collapsed = new Set(this.collapsedIds)
      if (collapsed.size === 0) return this.callGroups

      const callById = new Map()
      for (const call of this.callViewModels) {
        callById.set(call.id, call)
      }
      const isHidden = (call) => {
        const visited = new Set()
        let parentId = call.parentId
        while (parentId != null) {
          if (visited.has(parentId)) break
          visited.add(parentId)
          if (collapsed.has(parentId)) return true
          parentId = callById.get(parentId)?.parentId ?? null
        }
        return false
      }

      return this.callGroups
        .map((group) => ({
          ...group,
          calls: group.calls.filter((call) => !isHidden(call)),
        }))
        .filter((group) => group.calls.length > 0)
    },

    /** 是否存在搜索词或类型/状态筛选。 */
    isFiltered() {
      return (
        this.searchQuery.trim() !== '' ||
        this.typeFilters.length > 0 ||
        this.statusFilters.length > 0
      )
    },

    /** 当前选中调用（从完整 callViewModels 解析，即使被筛选/折叠隐藏仍保留）。 */
    selectedCall() {
      if (this.selectedCallId == null) return null
      return this.callViewModels.find((call) => call.id === this.selectedCallId) ?? null
    },

    /** 选中调用的父调用。 */
    selectedParent() {
      const parentId = this.selectedCall?.parentId
      if (parentId == null) return null
      return this.callViewModels.find((call) => call.id === parentId) ?? null
    },

    /** 选中调用的子调用（按 childrenIds 顺序）。 */
    selectedChildren() {
      const childrenIds = this.selectedCall?.childrenIds
      if (!Array.isArray(childrenIds) || childrenIds.length === 0) return []
      const callById = new Map()
      for (const call of this.callViewModels) {
        callById.set(call.id, call)
      }
      const children = []
      for (const childId of childrenIds) {
        const child = callById.get(childId)
        if (child) children.push(child)
      }
      return children
    },
  },

  actions: {
    /**
     * 拉取并加载数据集。
     * @param {{ preserveSelection?: boolean, selectSessionId?: string | null }} [options]
     * @returns {Promise<boolean>}
     */
    async fetchDataset(options = {}) {
      const { preserveSelection = false, selectSessionId = null } = options ?? {}
      this.loading = true
      this.loadError = null
      try {
        const raw = await trajectoryApi.fetchDataset()
        const { dataset, summaryBySession, errors, warnings } = loadTrajectory(raw)

        if (errors.length > 0) {
          this.validationErrors = errors
          this.validationWarnings = warnings
          this.dataset = null
          this.summaryBySession = {}
          this.activeSessionId = null
          this.selectedCallId = null
          return false
        }

        this.dataset = dataset
        this.summaryBySession = summaryBySession
        this.validationErrors = []
        this.validationWarnings = warnings

        const sessions = Array.isArray(dataset.sessions) ? dataset.sessions : []
        const exists = (id) =>
          typeof id === 'string' && sessions.some((session) => session.id === id)
        let nextSessionId = null
        if (exists(selectSessionId)) {
          nextSessionId = selectSessionId
        } else if (preserveSelection && exists(this.activeSessionId)) {
          nextSessionId = this.activeSessionId
        } else {
          const sample = sessions.find((session) => session.source !== 'imported')
          nextSessionId = sample ? sample.id : sessions[0]?.id ?? null
        }

        this.activeSessionId = nextSessionId
        this.selectedCallId = this.callViewModels[0]?.id ?? null
        this.searchQuery = ''
        this.typeFilters = []
        this.statusFilters = []
        this.collapsedIds = []
        return true
      } catch (error) {
        this.loadError = normalizeApiError(error)
        return false
      } finally {
        this.loading = false
      }
    },

    /**
     * 切换当前会话并重置选中/搜索/筛选/折叠。
     * @param {string} sessionId
     */
    selectSession(sessionId) {
      if (typeof sessionId !== 'string' || sessionId === '') return
      if (sessionId === this.activeSessionId) return
      const sessions = this.dataset?.sessions
      if (!Array.isArray(sessions) || !sessions.some((session) => session.id === sessionId)) {
        return
      }
      this.activeSessionId = sessionId
      this.selectedCallId = this.callViewModels[0]?.id ?? null
      this.searchQuery = ''
      this.typeFilters = []
      this.statusFilters = []
      this.collapsedIds = []
    },

    /**
     * 选中调用（null 表示清空选中）。
     * @param {string | null} callId
     */
    selectCall(callId) {
      if (callId == null) {
        this.selectedCallId = null
        return
      }
      if (!this.callViewModels.some((call) => call.id === callId)) return
      this.selectedCallId = callId
    },

    /**
     * 更新搜索关键词。
     * @param {string} query
     */
    setSearchQuery(query) {
      this.searchQuery = typeof query === 'string' ? query : ''
    },

    /**
     * 更新类型筛选（空数组表示不过滤）。
     * @param {string[]} types
     */
    setTypeFilters(types) {
      this.typeFilters = normalizeEnumFilters(types, VALID_TYPES)
    },

    /**
     * 更新状态筛选（空数组表示不过滤）。
     * @param {string[]} statuses
     */
    setStatusFilters(statuses) {
      this.statusFilters = normalizeEnumFilters(statuses, VALID_STATUSES)
    },

    /** 清除搜索词与类型/状态筛选。 */
    clearFilters() {
      this.searchQuery = ''
      this.typeFilters = []
      this.statusFilters = []
    },

    /**
     * 切换父调用的折叠状态。
     * @param {string} callId
     */
    toggleCollapse(callId) {
      if (typeof callId !== 'string' || callId === '') {
        return
      }
      const index = this.collapsedIds.indexOf(callId)
      if (index === -1) {
        this.collapsedIds.push(callId)
      } else {
        this.collapsedIds.splice(index, 1)
      }
    },

    /**
     * 导入数据集并刷新当前数据。
     * @param {Object} dataset 原始 Dataset JSON
     * @returns {Promise<{ success: boolean, importedSessionIds: string[], importedCount: number }>}
     */
    async importDataset(dataset) {
      this.importing = true
      this.importError = null
      this.lastImportResult = null
      try {
        const response = await trajectoryApi.importDataset(dataset)
        const result = normalizeImportResult(response)
        this.lastImportResult = result
        await this.fetchDataset({ selectSessionId: result.importedSessionIds[0] ?? null })
        return {
          success: true,
          importedSessionIds: result.importedSessionIds,
          importedCount: result.importedCount,
        }
      } catch (error) {
        this.importError = normalizeApiError(error)
        return { success: false, importedSessionIds: [], importedCount: 0 }
      } finally {
        this.importing = false
      }
    },

    /**
     * 一键转换 DeepSeek Harness 会话日志（.zip / .jsonl / .jsonl.zstd）为 schema v1.0 数据集并导入。
     * @param {File | Blob} file 日志文件
     * @returns {Promise<{ success: boolean, importedSessionIds: string[], importedCount: number, dataset: Object | null }>}
     */
    async convertLogFile(file) {
      this.importing = true
      this.importError = null
      this.lastImportResult = null
      try {
        const response = await trajectoryApi.convertSessionLog(file)
        const result = normalizeImportResult(response)
        this.lastImportResult = result
        await this.fetchDataset({ selectSessionId: result.importedSessionIds[0] ?? null })
        return {
          success: true,
          importedSessionIds: result.importedSessionIds,
          importedCount: result.importedCount,
          dataset:
            result.dataset && typeof result.dataset === 'object' ? result.dataset : null,
        }
      } catch (error) {
        this.importError = normalizeApiError(error)
        return { success: false, importedSessionIds: [], importedCount: 0, dataset: null }
      } finally {
        this.importing = false
      }
    },

    /**
     * 删除导入会话并刷新数据集。
     * @param {string} sessionId
     * @returns {Promise<{ success: boolean, error: Object | null }>}
     */
    async deleteImportedSession(sessionId) {
      const sessions = this.dataset?.sessions
      const target = Array.isArray(sessions)
        ? sessions.find((session) => session.id === sessionId)
        : null
      if (!target || target.source !== 'imported') {
        return {
          success: false,
          error: {
            status: 0,
            code: 'READONLY_SESSION',
            message: '内置示例会话为只读，不可删除',
            details: [],
          },
        }
      }
      try {
        await trajectoryApi.deleteSession(sessionId)
        await this.fetchDataset()
        return { success: true, error: null }
      } catch (error) {
        return { success: false, error: normalizeApiError(error) }
      }
    },
  },
})
