import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

vi.mock('@/api/trajectoryApi.js', () => ({
  fetchDataset: vi.fn(),
  importDataset: vi.fn(),
  convertSessionLog: vi.fn(),
  deleteSession: vi.fn(),
}))

import * as trajectoryApi from '@/api/trajectoryApi.js'
import { useTrajectoryStore } from '@/stores/trajectory.js'

/**
 * 构造 2026-12-15 09:MM:SS.mmm+08:00 时间字符串。
 * @param {number} minutes
 * @param {number} seconds
 * @param {number} [ms]
 * @returns {string}
 */
const at = (minutes, seconds, ms = 0) =>
  `2026-12-15T09:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}.${String(ms).padStart(3, '0')}+08:00`

/** 主示例会话：含多轮、父子层级、错误调用、运行中/取消调用与可选字段。 */
function makeMainSession() {
  return {
    id: 'sess-main',
    workspaceId: 'ws-1',
    title: '排查并修复支付回调超时',
    agent: 'deepseek-harness',
    model: 'deepseek-chat',
    status: 'success',
    startTime: at(30, 0),
    endTime: at(30, 40),
    totalDurationMs: 40000,
    rounds: [
      { round: 1, title: '定位超时原因' },
      { round: 2 },
      { round: 3, title: '收尾总结' },
    ],
    calls: [
      {
        id: 'c-01',
        parentId: null,
        round: 1,
        turn: 1,
        seq: 1,
        type: 'user',
        name: '用户输入',
        status: 'success',
        startTime: at(30, 0),
        endTime: at(30, 0, 200),
        durationMs: 200,
        summary: '用户反馈支付回调超时',
        preview: '支付回调最近偶发超时，请帮忙排查',
        raw: { message: '支付回调最近偶发超时，请帮忙排查' },
      },
      {
        id: 'c-02',
        parentId: 'c-01',
        round: 1,
        turn: 2,
        seq: 2,
        type: 'llm',
        name: 'deepseek-chat',
        status: 'success',
        startTime: at(30, 0, 500),
        endTime: at(30, 3),
        durationMs: 2500,
        summary: '分析支付回调超时原因',
        tokenUsage: { input: 100, output: 200, total: 300 },
        timing: { timeToFirstTokenMs: 120, generationMs: 1800, throughputTokPerSec: 111.1 },
      },
      {
        id: 'c-03',
        parentId: 'c-02',
        round: 1,
        turn: 3,
        seq: 3,
        type: 'tool',
        name: 'read_file',
        status: 'error',
        startTime: at(30, 3, 200),
        endTime: at(30, 4, 200),
        durationMs: 1000,
        summary: '读取配置文件失败',
        error: { code: 'TOOL_TIMEOUT', message: '工具执行超时', detail: 'after 1000ms' },
      },
      {
        id: 'c-04',
        parentId: 'c-01',
        round: 2,
        turn: 1,
        seq: 4,
        type: 'llm',
        name: 'deepseek-chat',
        status: 'running',
        startTime: at(30, 10),
        durationMs: 1500,
        summary: '生成修复方案',
      },
      {
        id: 'c-05',
        parentId: 'c-01',
        round: 2,
        turn: 2,
        seq: 5,
        type: 'system',
        name: '心跳',
        status: 'cancelled',
        startTime: at(30, 20),
        endTime: at(30, 21),
        durationMs: 1000,
        summary: '任务被取消',
      },
    ],
  }
}

/** 较早开始的内置示例会话（同属 ws-1，用于侧边栏倒序）。 */
function makeOldSession() {
  return {
    id: 'sess-old',
    workspaceId: 'ws-1',
    title: '历史会话：优化日志输出',
    agent: 'deepseek-harness',
    model: 'deepseek-chat',
    status: 'cancelled',
    startTime: at(20, 0),
    endTime: at(20, 1),
    totalDurationMs: 1000,
    rounds: [{ round: 1, title: '旧会话轮次' }],
    calls: [
      {
        id: 'c-old-1',
        parentId: null,
        round: 1,
        seq: 1,
        type: 'user',
        name: '用户输入',
        status: 'cancelled',
        startTime: at(20, 0),
        endTime: at(20, 0, 300),
        durationMs: 300,
        summary: '旧会话的用户输入',
      },
    ],
  }
}

/** ws-2 的内置示例会话。 */
function makeSecondSession() {
  return {
    id: 'sess-second',
    workspaceId: 'ws-2',
    title: '验证沙箱环境',
    agent: 'deepseek-harness',
    model: 'deepseek-chat',
    status: 'running',
    startTime: at(40, 0),
    endTime: at(40, 2),
    totalDurationMs: 2000,
    rounds: [{ round: 1, title: '沙箱验证' }],
    calls: [
      {
        id: 'c-sec-1',
        parentId: null,
        round: 1,
        seq: 1,
        type: 'user',
        name: '用户输入',
        status: 'success',
        startTime: at(40, 0),
        endTime: at(40, 0, 500),
        durationMs: 500,
        summary: '验证沙箱输入',
      },
      {
        id: 'c-sec-2',
        parentId: 'c-sec-1',
        round: 1,
        seq: 2,
        type: 'llm',
        name: 'deepseek-chat',
        status: 'success',
        startTime: at(40, 1),
        endTime: at(40, 2),
        durationMs: 1000,
        summary: '验证沙箱回答',
        tokenUsage: { total: 50 },
      },
    ],
  }
}

/** 导入会话一（归属 ws-1）。 */
function makeImportedSession1() {
  return {
    id: 'sess-imp-1',
    workspaceId: 'ws-1',
    title: '导入的排查会话',
    agent: 'imported-agent',
    model: 'deepseek-chat',
    status: 'success',
    source: 'imported',
    startTime: at(35, 0),
    endTime: at(35, 2),
    totalDurationMs: 2000,
    rounds: [{ round: 1, title: '导入轮次' }],
    calls: [
      {
        id: 'c-imp1-1',
        parentId: null,
        round: 1,
        seq: 1,
        type: 'user',
        name: '用户输入',
        status: 'success',
        startTime: at(35, 0),
        endTime: at(35, 1),
        durationMs: 1000,
        summary: '导入的用户输入',
      },
      {
        id: 'c-imp1-2',
        parentId: 'c-imp1-1',
        round: 1,
        seq: 2,
        type: 'llm',
        name: 'deepseek-chat',
        status: 'success',
        startTime: at(35, 1),
        endTime: at(35, 2),
        durationMs: 1000,
        summary: '导入的模型回答',
        tokenUsage: { total: 120 },
      },
    ],
  }
}

/** 导入会话二（归属仅被导入会话引用的 ws-3）。 */
function makeImportedSession2() {
  return {
    id: 'sess-imp-2',
    workspaceId: 'ws-3',
    title: '导入的系统事件会话',
    agent: 'imported-agent',
    model: 'deepseek-chat',
    status: 'success',
    source: 'imported',
    startTime: at(45, 0),
    endTime: at(45, 1),
    totalDurationMs: 1000,
    rounds: [{ round: 1, title: '系统事件' }],
    calls: [
      {
        id: 'c-imp2-1',
        parentId: null,
        round: 1,
        seq: 1,
        type: 'system',
        name: '系统事件',
        status: 'success',
        startTime: at(45, 0),
        endTime: at(45, 0, 600),
        durationMs: 600,
        summary: '导入的系统事件',
      },
    ],
  }
}

/** 完整数据集夹具（3 个工作区、3 个示例会话、2 个导入会话）。 */
function makeDataset() {
  return {
    schemaVersion: '1.0',
    generatedAt: '2026-12-15T11:05:00.000+08:00',
    workspaces: [
      { id: 'ws-1', name: 'agent-core 研发工作区' },
      { id: 'ws-2', name: 'sandbox 快速验证' },
      { id: 'ws-3', name: '临时导入工作区' },
    ],
    sessions: [
      makeMainSession(),
      makeOldSession(),
      makeImportedSession1(),
      makeSecondSession(),
      makeImportedSession2(),
    ],
  }
}

/** 无导入会话的数据集（ws-3 无示例会话）。 */
function makeDatasetWithoutImported() {
  const dataset = makeDataset()
  dataset.sessions = dataset.sessions.filter((session) => session.source !== 'imported')
  return dataset
}

/** 导入 sess-imp-3 后的数据集。 */
function makeDatasetAfterImport() {
  const dataset = makeDataset()
  dataset.workspaces = [...dataset.workspaces, { id: 'ws-4', name: '新导入工作区' }]
  dataset.sessions = [
    ...dataset.sessions,
    {
      id: 'sess-imp-3',
      workspaceId: 'ws-4',
      title: '新导入会话',
      agent: 'imported-agent',
      model: 'deepseek-chat',
      status: 'success',
      source: 'imported',
      startTime: at(50, 0),
      endTime: at(50, 2),
      totalDurationMs: 2000,
      rounds: [{ round: 1, title: '新导入轮次' }],
      calls: [
        {
          id: 'c-imp3-1',
          parentId: null,
          round: 1,
          seq: 1,
          type: 'user',
          name: '用户输入',
          status: 'success',
          startTime: at(50, 0),
          endTime: at(50, 1),
          durationMs: 1000,
          summary: '新导入的用户输入',
        },
        {
          id: 'c-imp3-2',
          parentId: 'c-imp3-1',
          round: 1,
          seq: 2,
          type: 'llm',
          name: 'deepseek-chat',
          status: 'success',
          startTime: at(50, 1),
          endTime: at(50, 2),
          durationMs: 1000,
          summary: '新导入的模型回答',
          tokenUsage: { total: 80 },
        },
      ],
    },
  ]
  return dataset
}

/** 删除 sess-imp-1 后的数据集。 */
function makeDatasetAfterDelete() {
  const dataset = makeDataset()
  dataset.sessions = dataset.sessions.filter((session) => session.id !== 'sess-imp-1')
  return dataset
}

/**
 * 加载数据集并返回已就绪的 store。
 * @param {Object} [dataset]
 * @returns {Promise<Object>}
 */
async function createLoadedStore(dataset = makeDataset()) {
  trajectoryApi.fetchDataset.mockResolvedValue(dataset)
  const store = useTrajectoryStore()
  await expect(store.fetchDataset()).resolves.toBe(true)
  return store
}

describe('useTrajectoryStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.resetAllMocks()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('空状态下 getters 返回安全默认值', () => {
    const store = useTrajectoryStore()
    expect(store.workspaces).toEqual([])
    expect(store.sidebarItems).toEqual([])
    expect(store.activeSession).toBeNull()
    expect(store.activeSummary).toBeNull()
    expect(store.callViewModels).toEqual([])
    expect(store.filterResult).toEqual({ groups: [], matchedCount: 0, totalCount: 0 })
    expect(store.callGroups).toEqual([])
    expect(store.matchedCount).toBe(0)
    expect(store.totalCount).toBe(0)
    expect(store.visibleCallGroups).toEqual([])
    expect(store.isFiltered).toBe(false)
    expect(store.selectedCall).toBeNull()
    expect(store.selectedParent).toBeNull()
    expect(store.selectedChildren).toEqual([])
  })

  it('fetchDataset 成功加载数据集、摘要与告警，并默认选中主示例会话及首条调用', async () => {
    let resolveFetch
    trajectoryApi.fetchDataset.mockReturnValue(
      new Promise((resolve) => {
        resolveFetch = resolve
      }),
    )
    const store = useTrajectoryStore()
    const pending = store.fetchDataset()
    expect(store.loading).toBe(true)
    resolveFetch(makeDataset())
    await expect(pending).resolves.toBe(true)

    expect(store.loading).toBe(false)
    expect(store.loadError).toBeNull()
    expect(store.dataset).toEqual(makeDataset())
    expect(store.workspaces).toEqual(makeDataset().workspaces)
    expect(store.summaryBySession['sess-main']).toEqual({
      totalDurationMs: 40000,
      roundCount: 2,
      callCount: 5,
      statusCounts: { success: 2, error: 1, cancelled: 1, running: 1 },
      typeCounts: { user: 1, llm: 2, tool: 1, system: 1 },
      tokenTotal: 300,
    })
    expect(Object.keys(store.summaryBySession).sort()).toEqual([
      'sess-imp-1',
      'sess-imp-2',
      'sess-main',
      'sess-old',
      'sess-second',
    ])
    expect(store.validationErrors).toEqual([])
    expect(store.validationWarnings).toEqual([
      { path: 'sessions[0].rounds[2].round', message: 'rounds 中的第 3 轮在调用中不存在' },
    ])
    expect(store.activeSessionId).toBe('sess-main')
    expect(store.selectedCallId).toBe('c-01')
    expect(store.activeSession.id).toBe('sess-main')
    expect(store.activeSummary).toEqual(store.summaryBySession['sess-main'])
    expect(store.callViewModels.map((call) => call.id)).toEqual([
      'c-01',
      'c-02',
      'c-03',
      'c-04',
      'c-05',
    ])
    expect(store.searchQuery).toBe('')
    expect(store.typeFilters).toEqual([])
    expect(store.statusFilters).toEqual([])
    expect(store.collapsedIds).toEqual([])
  })

  it('fetchDataset 校验失败时写入错误并清空数据集与选中', async () => {
    const invalid = makeDataset()
    invalid.schemaVersion = '2.0'
    trajectoryApi.fetchDataset.mockResolvedValue(invalid)
    const store = useTrajectoryStore()

    await expect(store.fetchDataset()).resolves.toBe(false)

    expect(store.dataset).toBeNull()
    expect(store.summaryBySession).toEqual({})
    expect(store.activeSessionId).toBeNull()
    expect(store.selectedCallId).toBeNull()
    expect(store.loadError).toBeNull()
    expect(store.validationErrors).toEqual([
      { path: 'schemaVersion', message: 'schemaVersion 必须为 "1.0"' },
    ])
    expect(store.validationWarnings).toEqual([
      { path: 'sessions[0].rounds[2].round', message: 'rounds 中的第 3 轮在调用中不存在' },
    ])
    expect(store.activeSession).toBeNull()
    expect(store.activeSummary).toBeNull()
    expect(store.callViewModels).toEqual([])
    expect(store.loading).toBe(false)
  })

  it('fetchDataset API 失败时设置 loadError 并保留已有数据集与选中', async () => {
    const store = await createLoadedStore()
    store.selectSession('sess-second')
    store.selectCall('c-sec-2')

    const apiError = { status: 500, code: 'STORAGE_ERROR', message: '读取存储失败', details: [] }
    trajectoryApi.fetchDataset.mockRejectedValue(apiError)
    await expect(store.fetchDataset()).resolves.toBe(false)

    expect(store.loadError).toEqual(apiError)
    expect(store.loading).toBe(false)
    expect(store.dataset).toEqual(makeDataset())
    expect(store.activeSessionId).toBe('sess-second')
    expect(store.selectedCallId).toBe('c-sec-2')
    expect(store.validationErrors).toEqual([])

    trajectoryApi.fetchDataset.mockRejectedValue(new Error('boom'))
    await expect(store.fetchDataset()).resolves.toBe(false)
    expect(store.loadError).toEqual({
      status: 0,
      code: 'UNKNOWN_ERROR',
      message: '发生未知错误',
      details: [],
    })
    expect(store.dataset).toEqual(makeDataset())
    expect(store.activeSessionId).toBe('sess-second')
  })

  it('fetchDataset 会话选择优先级：selectSessionId > preserveSelection > 默认主示例会话', async () => {
    const store = await createLoadedStore()
    store.selectSession('sess-second')
    store.selectCall('c-sec-2')
    store.setSearchQuery('验证')
    store.setTypeFilters(['llm'])
    store.setStatusFilters(['success'])
    store.toggleCollapse('c-sec-1')

    // preserveSelection 保留当前会话，并重置选中/搜索/筛选/折叠
    await expect(store.fetchDataset({ preserveSelection: true })).resolves.toBe(true)
    expect(store.activeSessionId).toBe('sess-second')
    expect(store.selectedCallId).toBe('c-sec-1')
    expect(store.searchQuery).toBe('')
    expect(store.typeFilters).toEqual([])
    expect(store.statusFilters).toEqual([])
    expect(store.collapsedIds).toEqual([])

    // selectSessionId 优先于 preserveSelection
    await expect(
      store.fetchDataset({ preserveSelection: true, selectSessionId: 'sess-old' }),
    ).resolves.toBe(true)
    expect(store.activeSessionId).toBe('sess-old')
    expect(store.selectedCallId).toBe('c-old-1')

    // selectSessionId 不存在时回落到 preserveSelection
    await expect(
      store.fetchDataset({ preserveSelection: true, selectSessionId: 'sess-missing' }),
    ).resolves.toBe(true)
    expect(store.activeSessionId).toBe('sess-old')
    expect(store.selectedCallId).toBe('c-old-1')

    // 不保留时回到默认主示例会话
    await expect(store.fetchDataset()).resolves.toBe(true)
    expect(store.activeSessionId).toBe('sess-main')
    expect(store.selectedCallId).toBe('c-01')

    // 导入会话也可被显式选中
    await expect(store.fetchDataset({ selectSessionId: 'sess-imp-1' })).resolves.toBe(true)
    expect(store.activeSessionId).toBe('sess-imp-1')
    expect(store.selectedCallId).toBe('c-imp1-1')

    // preserveSelection 但当前会话已不在新数据集中时回到默认主示例会话
    trajectoryApi.fetchDataset.mockResolvedValue(makeDatasetWithoutImported())
    await expect(store.fetchDataset({ preserveSelection: true })).resolves.toBe(true)
    expect(store.activeSessionId).toBe('sess-main')
    expect(store.selectedCallId).toBe('c-01')
  })

  it('fetchDataset 数据集全为导入会话时默认选中第一条会话', async () => {
    const dataset = makeDataset()
    dataset.workspaces = [
      { id: 'ws-1', name: 'agent-core 研发工作区' },
      { id: 'ws-3', name: '临时导入工作区' },
    ]
    dataset.sessions = [makeImportedSession1(), makeImportedSession2()]

    const store = await createLoadedStore(dataset)

    expect(store.activeSessionId).toBe('sess-imp-1')
    expect(store.selectedCallId).toBe('c-imp1-1')
    expect(store.sidebarItems.map((group) => group.workspace.id)).toEqual(['__imported__'])
  })

  it('selectSession 切换会话时重置选中/搜索/筛选/折叠，同会话或不存在时直接返回', async () => {
    const store = await createLoadedStore()
    const importError = { status: 500, code: 'INTERNAL_ERROR', message: '导入失败', details: [] }
    store.importError = importError
    store.setSearchQuery('支付')
    store.setTypeFilters(['tool'])
    store.setStatusFilters(['error'])
    store.toggleCollapse('c-01')
    store.selectCall('c-03')

    store.selectSession('sess-second')
    expect(store.activeSessionId).toBe('sess-second')
    expect(store.selectedCallId).toBe('c-sec-1')
    expect(store.searchQuery).toBe('')
    expect(store.typeFilters).toEqual([])
    expect(store.statusFilters).toEqual([])
    expect(store.collapsedIds).toEqual([])
    expect(store.importError).toEqual(importError)

    // 同一会话：直接返回，不重置
    store.setSearchQuery('沙箱')
    store.setTypeFilters(['llm'])
    store.toggleCollapse('c-sec-1')
    store.selectCall('c-sec-2')
    store.selectSession('sess-second')
    expect(store.searchQuery).toBe('沙箱')
    expect(store.typeFilters).toEqual(['llm'])
    expect(store.collapsedIds).toEqual(['c-sec-1'])
    expect(store.selectedCallId).toBe('c-sec-2')

    // 不存在的会话：直接返回，不改变状态
    store.selectSession('sess-missing')
    expect(store.activeSessionId).toBe('sess-second')
    expect(store.searchQuery).toBe('沙箱')
    expect(store.selectedCallId).toBe('c-sec-2')

    // 非法参数：直接返回
    store.selectSession(null)
    store.selectSession('')
    expect(store.activeSessionId).toBe('sess-second')
  })

  it('selectCall 支持合法 id、未知 id 忽略、null 清空，且不改变筛选状态', async () => {
    const store = await createLoadedStore()
    store.setTypeFilters(['user'])
    store.setSearchQuery('用户')

    store.selectCall('c-03')
    expect(store.selectedCallId).toBe('c-03')
    expect(store.selectedCall.id).toBe('c-03')
    expect(store.selectedParent.id).toBe('c-02')

    store.selectCall('c-missing')
    expect(store.selectedCallId).toBe('c-03')
    expect(store.selectedCall.id).toBe('c-03')

    // 被筛选隐藏的调用仍可被选中并解析
    store.selectCall('c-05')
    expect(store.selectedCallId).toBe('c-05')
    expect(store.selectedCall.id).toBe('c-05')
    expect(store.callGroups.flatMap((group) => group.calls).map((call) => call.id)).toEqual([
      'c-01',
    ])
    expect(store.typeFilters).toEqual(['user'])
    expect(store.searchQuery).toBe('用户')

    store.selectCall(null)
    expect(store.selectedCallId).toBeNull()
    expect(store.selectedCall).toBeNull()
    expect(store.selectedParent).toBeNull()
    expect(store.selectedChildren).toEqual([])
    expect(store.typeFilters).toEqual(['user'])
    expect(store.searchQuery).toBe('用户')
  })

  it('setTypeFilters / setStatusFilters 仅保留合法枚举并去重，非数组视为空', async () => {
    const store = await createLoadedStore()

    store.setTypeFilters(['tool', 'bogus', 'tool', 'user', 123, null, 'llm'])
    expect(store.typeFilters).toEqual(['tool', 'user', 'llm'])

    store.setStatusFilters(['error', 'nope', 'error', 'running', 'failed'])
    expect(store.statusFilters).toEqual(['error', 'running'])

    store.setTypeFilters('tool')
    expect(store.typeFilters).toEqual([])
    store.setTypeFilters(null)
    expect(store.typeFilters).toEqual([])
    store.setStatusFilters({ 0: 'error' })
    expect(store.statusFilters).toEqual([])
    store.setStatusFilters(undefined)
    expect(store.statusFilters).toEqual([])
  })

  it('clearFilters 清空搜索与类型/状态筛选且保留选中调用', async () => {
    const store = await createLoadedStore()
    store.selectCall('c-03')
    store.setSearchQuery('支付')
    store.setTypeFilters(['tool'])
    store.setStatusFilters(['error'])
    expect(store.isFiltered).toBe(true)

    store.clearFilters()

    expect(store.searchQuery).toBe('')
    expect(store.typeFilters).toEqual([])
    expect(store.statusFilters).toEqual([])
    expect(store.isFiltered).toBe(false)
    expect(store.selectedCallId).toBe('c-03')
  })

  it('isFiltered 依据 trim 后的搜索词与筛选数组判定', async () => {
    const store = await createLoadedStore()
    expect(store.isFiltered).toBe(false)

    store.setSearchQuery('   ')
    expect(store.isFiltered).toBe(false)

    store.setSearchQuery('支付')
    expect(store.isFiltered).toBe(true)

    store.setSearchQuery(123)
    expect(store.searchQuery).toBe('')
    expect(store.isFiltered).toBe(false)

    store.setTypeFilters(['tool'])
    expect(store.isFiltered).toBe(true)

    store.setTypeFilters([])
    store.setStatusFilters(['error'])
    expect(store.isFiltered).toBe(true)
  })

  it('toggleCollapse 切换折叠 id 且不改变选中调用', async () => {
    const store = await createLoadedStore()
    store.selectCall('c-02')

    store.toggleCollapse('c-01')
    expect(store.collapsedIds).toEqual(['c-01'])
    store.toggleCollapse('c-02')
    expect(store.collapsedIds).toEqual(['c-01', 'c-02'])
    store.toggleCollapse('c-01')
    expect(store.collapsedIds).toEqual(['c-02'])
    store.toggleCollapse('')
    store.toggleCollapse(null)
    expect(store.collapsedIds).toEqual(['c-02'])
    expect(store.selectedCallId).toBe('c-02')
  })

  it('filterResult 过滤调用并依据 rounds 回填轮次标题', async () => {
    const store = await createLoadedStore()

    const result = store.filterResult
    expect(result.matchedCount).toBe(5)
    expect(result.totalCount).toBe(5)
    expect(result.groups.map((group) => group.round)).toEqual([1, 2])
    expect(result.groups[0].title).toBe('定位超时原因')
    expect(result.groups[1].title).toBeNull()
    expect(result.groups[0].calls.map((call) => call.id)).toEqual(['c-01', 'c-02', 'c-03'])
    expect(result.groups[1].calls.map((call) => call.id)).toEqual(['c-04', 'c-05'])
    expect(result.groups[0].roundDurationMs).toBe(4200)
    expect(result.groups[1].roundDurationMs).toBe(11000)
    expect(store.callGroups).toEqual(result.groups)
    expect(store.matchedCount).toBe(5)
    expect(store.totalCount).toBe(5)

    store.setTypeFilters(['llm'])
    expect(store.filterResult.matchedCount).toBe(2)
    expect(store.filterResult.totalCount).toBe(5)
    expect(store.callGroups.map((group) => group.round)).toEqual([1, 2])
    expect(store.callGroups[0].title).toBe('定位超时原因')
    expect(store.callGroups[0].calls.map((call) => call.id)).toEqual(['c-02'])
    expect(store.callGroups[1].title).toBeNull()
    expect(store.callGroups[1].calls.map((call) => call.id)).toEqual(['c-04'])

    store.clearFilters()
    store.setSearchQuery('支付')
    expect(store.matchedCount).toBe(2)
    expect(store.callGroups.map((group) => group.round)).toEqual([1])
    expect(store.callGroups[0].calls.map((call) => call.id)).toEqual(['c-01', 'c-02'])
    expect(store.totalCount).toBe(5)

    store.clearFilters()
    store.setSearchQuery('不存在的关键词')
    expect(store.matchedCount).toBe(0)
    expect(store.callGroups).toEqual([])

    store.clearFilters()
    store.setStatusFilters(['error'])
    expect(store.matchedCount).toBe(1)
    expect(store.callGroups.map((group) => group.round)).toEqual([1])
    expect(store.callGroups[0].calls.map((call) => call.id)).toEqual(['c-03'])

    store.clearFilters()
    store.setSearchQuery('  支付  ')
    expect(store.matchedCount).toBe(2)
    expect(store.callGroups[0].calls.map((call) => call.id)).toEqual(['c-01', 'c-02'])
  })

  it('visibleCallGroups 折叠父调用时隐藏全部后代并丢弃空分组，计数与轮次耗时不变', async () => {
    const store = await createLoadedStore()

    store.toggleCollapse('c-01')
    const collapsedView = store.visibleCallGroups
    expect(collapsedView.map((group) => group.round)).toEqual([1])
    expect(collapsedView[0].title).toBe('定位超时原因')
    expect(collapsedView[0].calls.map((call) => call.id)).toEqual(['c-01'])
    expect(collapsedView[0].roundDurationMs).toBe(4200)
    expect(store.matchedCount).toBe(5)
    expect(store.totalCount).toBe(5)

    // 展开 c-01、折叠 c-02：仅隐藏孙调用 c-03
    store.toggleCollapse('c-01')
    store.toggleCollapse('c-02')
    expect(store.visibleCallGroups.map((group) => group.round)).toEqual([1, 2])
    expect(store.visibleCallGroups[0].calls.map((call) => call.id)).toEqual(['c-01', 'c-02'])
    expect(store.visibleCallGroups[1].calls.map((call) => call.id)).toEqual(['c-04', 'c-05'])
    expect(store.visibleCallGroups[0].roundDurationMs).toBe(4200)

    // 全部展开
    store.toggleCollapse('c-02')
    expect(store.visibleCallGroups[0].calls.map((call) => call.id)).toEqual([
      'c-01',
      'c-02',
      'c-03',
    ])
    expect(store.visibleCallGroups[1].calls.map((call) => call.id)).toEqual(['c-04', 'c-05'])

    // 筛选 + 折叠：匹配计数不因折叠减少
    store.setStatusFilters(['success'])
    expect(store.matchedCount).toBe(2)
    store.toggleCollapse('c-01')
    expect(store.visibleCallGroups).toHaveLength(1)
    expect(store.visibleCallGroups[0].calls.map((call) => call.id)).toEqual(['c-01'])
    expect(store.matchedCount).toBe(2)
    expect(store.totalCount).toBe(5)
  })

  it('sidebarItems 按工作区分组并追加虚拟「本地导入」分组，按 startTime 倒序且字段完整', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-15T12:30:00.000+08:00'))
    const store = await createLoadedStore()

    const groups = store.sidebarItems
    expect(groups.map((group) => group.workspace)).toEqual([
      { id: 'ws-1', name: 'agent-core 研发工作区' },
      { id: 'ws-2', name: 'sandbox 快速验证' },
      { id: '__imported__', name: '本地导入' },
    ])
    expect(groups.map((group) => group.sessionCount)).toEqual([2, 1, 2])
    expect(groups.map((group) => group.sessions.length)).toEqual([2, 1, 2])

    expect(groups[0].sessions.map((item) => item.sessionId)).toEqual(['sess-main', 'sess-old'])
    expect(groups[0].sessions[0]).toEqual({
      sessionId: 'sess-main',
      workspaceId: 'ws-1',
      title: '排查并修复支付回调超时',
      roundCount: 2,
      callCount: 5,
      totalDurationMs: 40000,
      status: 'success',
      startTime: at(30, 0),
      relativeTime: '3 小时前',
      source: 'sample',
    })
    expect(groups[0].sessions[1]).toEqual({
      sessionId: 'sess-old',
      workspaceId: 'ws-1',
      title: '历史会话：优化日志输出',
      roundCount: 1,
      callCount: 1,
      totalDurationMs: 1000,
      status: 'cancelled',
      startTime: at(20, 0),
      relativeTime: '3 小时前',
      source: 'sample',
    })
    expect(groups[1].sessions[0]).toEqual({
      sessionId: 'sess-second',
      workspaceId: 'ws-2',
      title: '验证沙箱环境',
      roundCount: 1,
      callCount: 2,
      totalDurationMs: 2000,
      status: 'running',
      startTime: at(40, 0),
      relativeTime: '2 小时前',
      source: 'sample',
    })
    expect(groups[2].sessions.map((item) => item.sessionId)).toEqual([
      'sess-imp-2',
      'sess-imp-1',
    ])
    expect(groups[2].sessions[0]).toEqual({
      sessionId: 'sess-imp-2',
      workspaceId: 'ws-3',
      title: '导入的系统事件会话',
      roundCount: 1,
      callCount: 1,
      totalDurationMs: 1000,
      status: 'success',
      startTime: at(45, 0),
      relativeTime: '2 小时前',
      source: 'imported',
    })
    expect(groups[2].sessions[1]).toEqual({
      sessionId: 'sess-imp-1',
      workspaceId: 'ws-1',
      title: '导入的排查会话',
      roundCount: 1,
      callCount: 2,
      totalDurationMs: 2000,
      status: 'success',
      startTime: at(35, 0),
      relativeTime: '2 小时前',
      source: 'imported',
    })

    // summaryBySession 缺失时回退 computeSessionSummary
    store.summaryBySession = {}
    expect(store.sidebarItems[0].sessions[0]).toMatchObject({
      sessionId: 'sess-main',
      roundCount: 2,
      callCount: 5,
      totalDurationMs: 40000,
    })
    expect(store.activeSummary).toEqual({
      totalDurationMs: 40000,
      roundCount: 2,
      callCount: 5,
      statusCounts: { success: 2, error: 1, cancelled: 1, running: 1 },
      typeCounts: { user: 1, llm: 2, tool: 1, system: 1 },
      tokenTotal: 300,
    })
  })

  it('sidebarItems 无导入会话时隐藏虚拟「本地导入」分组，无会话的工作区不显示', async () => {
    const store = await createLoadedStore(makeDatasetWithoutImported())

    expect(store.workspaces.map((workspace) => workspace.id)).toEqual(['ws-1', 'ws-2', 'ws-3'])
    expect(store.sidebarItems.map((group) => group.workspace)).toEqual([
      { id: 'ws-1', name: 'agent-core 研发工作区' },
      { id: 'ws-2', name: 'sandbox 快速验证' },
    ])
    expect(store.sidebarItems[0].sessions.map((item) => item.sessionId)).toEqual([
      'sess-main',
      'sess-old',
    ])
  })

  it('selectedCall / selectedParent / selectedChildren 从完整视图模型解析父子关系', async () => {
    const store = await createLoadedStore()

    expect(store.selectedCall.id).toBe('c-01')
    expect(store.selectedParent).toBeNull()
    expect(store.selectedChildren.map((call) => call.id)).toEqual(['c-02', 'c-04', 'c-05'])

    store.selectCall('c-03')
    expect(store.selectedCall.id).toBe('c-03')
    expect(store.selectedParent.id).toBe('c-02')
    expect(store.selectedChildren).toEqual([])

    store.selectCall('c-02')
    expect(store.selectedParent.id).toBe('c-01')
    expect(store.selectedChildren.map((call) => call.id)).toEqual(['c-03'])

    // 被筛选与折叠隐藏时仍保留解析结果
    store.setStatusFilters(['error'])
    store.toggleCollapse('c-01')
    expect(store.visibleCallGroups).toEqual([])
    expect(store.selectedCall.id).toBe('c-02')
    expect(store.selectedParent.id).toBe('c-01')
    expect(store.selectedChildren.map((call) => call.id)).toEqual(['c-03'])
  })

  it('importDataset 成功记录结果、刷新数据集并选中首个导入会话及首条调用', async () => {
    const store = await createLoadedStore()
    store.selectSession('sess-second')
    store.selectCall('c-sec-2')
    store.setSearchQuery('沙箱')
    store.setTypeFilters(['llm'])
    store.setStatusFilters(['success'])
    store.toggleCollapse('c-sec-1')

    const payload = {
      schemaVersion: '1.0',
      generatedAt: '2026-12-15T11:05:00.000+08:00',
      workspaces: [{ id: 'ws-4', name: '新导入工作区' }],
      sessions: [],
    }
    const importResponse = {
      importId: 'imp-1',
      importedCount: 1,
      importedSessionIds: ['sess-imp-3'],
      importedWorkspaceIds: ['ws-4'],
    }
    let resolveImport
    trajectoryApi.importDataset.mockReturnValue(
      new Promise((resolve) => {
        resolveImport = resolve
      }),
    )
    trajectoryApi.fetchDataset.mockResolvedValue(makeDatasetAfterImport())

    const pending = store.importDataset(payload)
    expect(store.importing).toBe(true)
    expect(store.importError).toBeNull()
    expect(store.lastImportResult).toBeNull()
    resolveImport(importResponse)
    const result = await pending

    expect(result).toEqual({
      success: true,
      importedSessionIds: ['sess-imp-3'],
      importedCount: 1,
    })
    expect(trajectoryApi.importDataset).toHaveBeenCalledWith(payload)
    expect(trajectoryApi.fetchDataset).toHaveBeenCalledTimes(2)
    expect(store.lastImportResult).toEqual(importResponse)
    expect(store.importing).toBe(false)
    expect(store.importError).toBeNull()
    expect(store.dataset).toEqual(makeDatasetAfterImport())
    expect(store.activeSessionId).toBe('sess-imp-3')
    expect(store.selectedCallId).toBe('c-imp3-1')
    expect(store.searchQuery).toBe('')
    expect(store.typeFilters).toEqual([])
    expect(store.statusFilters).toEqual([])
    expect(store.collapsedIds).toEqual([])
    expect(store.sidebarItems.map((group) => group.workspace.id)).toEqual([
      'ws-1',
      'ws-2',
      '__imported__',
    ])
    expect(store.sidebarItems[2].sessions.map((item) => item.sessionId)).toEqual([
      'sess-imp-3',
      'sess-imp-2',
      'sess-imp-1',
    ])
  })

  it('importDataset 成功但响应缺少字段时按安全默认兜底', async () => {
    const store = await createLoadedStore()
    trajectoryApi.importDataset.mockResolvedValue({
      importId: 'imp-2',
      importedSessionIds: 'bad',
    })
    trajectoryApi.fetchDataset.mockResolvedValue(makeDataset())

    const result = await store.importDataset({ schemaVersion: '1.0' })

    expect(result).toEqual({ success: true, importedSessionIds: [], importedCount: 0 })
    expect(store.lastImportResult).toEqual({
      importId: 'imp-2',
      importedCount: 0,
      importedSessionIds: [],
      importedWorkspaceIds: [],
    })
    expect(trajectoryApi.fetchDataset).toHaveBeenCalledTimes(2)
    expect(store.activeSessionId).toBe('sess-main')
    expect(store.selectedCallId).toBe('c-01')
    expect(store.importing).toBe(false)
  })

  it('importDataset 失败时设置 importError 且不改动任何现有状态', async () => {
    const store = await createLoadedStore()
    store.selectSession('sess-second')
    store.selectCall('c-sec-2')
    store.setSearchQuery('沙箱')
    store.setTypeFilters(['llm'])
    store.setStatusFilters(['success'])
    store.toggleCollapse('c-sec-1')
    trajectoryApi.fetchDataset.mockClear()

    const apiError = {
      status: 409,
      code: 'DUPLICATE_SESSION_ID',
      message: '会话 id 重复',
      details: [{ path: 'sessions[0].id', message: '会话 id "sess-main" 重复' }],
    }
    trajectoryApi.importDataset.mockRejectedValue(apiError)

    const result = await store.importDataset({ schemaVersion: '1.0' })

    expect(result).toEqual({ success: false, importedSessionIds: [], importedCount: 0 })
    expect(store.importError).toEqual(apiError)
    expect(store.importing).toBe(false)
    expect(store.lastImportResult).toBeNull()
    expect(trajectoryApi.fetchDataset).not.toHaveBeenCalled()
    expect(store.dataset).toEqual(makeDataset())
    expect(store.activeSessionId).toBe('sess-second')
    expect(store.selectedCallId).toBe('c-sec-2')
    expect(store.searchQuery).toBe('沙箱')
    expect(store.typeFilters).toEqual(['llm'])
    expect(store.statusFilters).toEqual(['success'])
    expect(store.collapsedIds).toEqual(['c-sec-1'])
  })

  it('convertLogFile 成功记录结果、刷新数据集并返回生成的数据集', async () => {
    const store = await createLoadedStore()
    const file = { name: 'session.v4.jsonl', size: 128 }
    const dataset = {
      schemaVersion: '1.0',
      generatedAt: '2026-12-16T10:00:00.000+08:00',
      workspaces: [{ id: 'ws-dsh', name: 'agent_trajectory' }],
      sessions: [{ id: 'sess-imp-3', workspaceId: 'ws-dsh', title: 'DSH 会话', calls: [] }],
    }
    const convertResponse = {
      importId: 'imp-3',
      importedCount: 1,
      importedSessionIds: ['sess-imp-3'],
      importedWorkspaceIds: ['ws-dsh'],
      dataset,
    }
    trajectoryApi.convertSessionLog.mockResolvedValue(convertResponse)
    trajectoryApi.fetchDataset.mockResolvedValue(makeDatasetAfterImport())

    const result = await store.convertLogFile(file)

    expect(result).toEqual({
      success: true,
      importedSessionIds: ['sess-imp-3'],
      importedCount: 1,
      dataset,
    })
    expect(trajectoryApi.convertSessionLog).toHaveBeenCalledWith(file)
    expect(store.lastImportResult).toEqual(convertResponse)
    expect(store.importing).toBe(false)
    expect(store.importError).toBeNull()
    expect(store.activeSessionId).toBe('sess-imp-3')
    expect(store.selectedCallId).toBe('c-imp3-1')
  })

  it('convertLogFile 失败时设置 importError 且不改动现有状态', async () => {
    const store = await createLoadedStore()
    trajectoryApi.fetchDataset.mockClear()
    const apiError = {
      status: 422,
      code: 'CONVERSION_FAILED',
      message: '未解析到 DeepSeek Harness 会话事件',
      details: [
        { path: '$', message: '请确认文件为 DSH 导出的 session*.jsonl[.zstd] 或其 ZIP 包' },
      ],
    }
    trajectoryApi.convertSessionLog.mockRejectedValue(apiError)

    const result = await store.convertLogFile({ name: 'bad.jsonl', size: 10 })

    expect(result).toEqual({
      success: false,
      importedSessionIds: [],
      importedCount: 0,
      dataset: null,
    })
    expect(store.importError).toEqual(apiError)
    expect(store.importing).toBe(false)
    expect(store.lastImportResult).toBeNull()
    expect(trajectoryApi.fetchDataset).not.toHaveBeenCalled()
    expect(store.activeSessionId).toBe('sess-main')
  })

  it('deleteImportedSession 对非导入或不存在的会话直接拒绝且不发起请求', async () => {
    const store = await createLoadedStore()
    trajectoryApi.deleteSession.mockResolvedValue({ deleted: true, sessionId: 'sess-main' })

    const readonlyResult = await store.deleteImportedSession('sess-main')
    expect(readonlyResult).toEqual({
      success: false,
      error: {
        status: 0,
        code: 'READONLY_SESSION',
        message: '内置示例会话为只读，不可删除',
        details: [],
      },
    })

    const missingResult = await store.deleteImportedSession('sess-missing')
    expect(missingResult).toEqual(readonlyResult)
    expect(trajectoryApi.deleteSession).not.toHaveBeenCalled()
    expect(store.dataset).toEqual(makeDataset())
    expect(store.activeSessionId).toBe('sess-main')
  })

  it('deleteImportedSession 成功后刷新数据集并回到默认主示例会话', async () => {
    const store = await createLoadedStore()
    store.selectSession('sess-imp-1')
    store.selectCall('c-imp1-2')
    store.setSearchQuery('导入')
    store.setTypeFilters(['llm'])
    store.setStatusFilters(['success'])
    store.toggleCollapse('c-imp1-1')

    trajectoryApi.deleteSession.mockResolvedValue({ deleted: true, sessionId: 'sess-imp-1' })
    trajectoryApi.fetchDataset.mockResolvedValue(makeDatasetAfterDelete())

    const result = await store.deleteImportedSession('sess-imp-1')

    expect(result).toEqual({ success: true, error: null })
    expect(trajectoryApi.deleteSession).toHaveBeenCalledWith('sess-imp-1')
    expect(trajectoryApi.fetchDataset).toHaveBeenCalledTimes(2)
    expect(store.dataset).toEqual(makeDatasetAfterDelete())
    expect(store.activeSessionId).toBe('sess-main')
    expect(store.selectedCallId).toBe('c-01')
    expect(store.searchQuery).toBe('')
    expect(store.typeFilters).toEqual([])
    expect(store.statusFilters).toEqual([])
    expect(store.collapsedIds).toEqual([])
    expect(store.sidebarItems[2].sessions.map((item) => item.sessionId)).toEqual(['sess-imp-2'])
  })

  it('deleteImportedSession 失败时返回归一化错误且不改动本地数据', async () => {
    const store = await createLoadedStore()
    store.selectSession('sess-imp-1')
    store.selectCall('c-imp1-2')
    store.setSearchQuery('导入')
    store.setTypeFilters(['llm'])
    store.toggleCollapse('c-imp1-1')
    trajectoryApi.fetchDataset.mockClear()

    const apiError = {
      status: 404,
      code: 'SESSION_NOT_FOUND',
      message: '会话不存在或已被删除',
      details: [],
    }
    trajectoryApi.deleteSession.mockRejectedValue(apiError)

    const result = await store.deleteImportedSession('sess-imp-1')

    expect(result).toEqual({ success: false, error: apiError })
    expect(trajectoryApi.deleteSession).toHaveBeenCalledWith('sess-imp-1')
    expect(trajectoryApi.fetchDataset).not.toHaveBeenCalled()
    expect(store.dataset).toEqual(makeDataset())
    expect(store.activeSessionId).toBe('sess-imp-1')
    expect(store.selectedCallId).toBe('c-imp1-2')
    expect(store.searchQuery).toBe('导入')
    expect(store.typeFilters).toEqual(['llm'])
    expect(store.collapsedIds).toEqual(['c-imp1-1'])

    trajectoryApi.deleteSession.mockRejectedValue(new Error('boom'))
    const fallbackResult = await store.deleteImportedSession('sess-imp-1')
    expect(fallbackResult).toEqual({
      success: false,
      error: { status: 0, code: 'UNKNOWN_ERROR', message: '发生未知错误', details: [] },
    })
    expect(store.activeSessionId).toBe('sess-imp-1')
  })
})
