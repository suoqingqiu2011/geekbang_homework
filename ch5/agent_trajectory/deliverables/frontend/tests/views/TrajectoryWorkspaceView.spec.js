import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import TrajectoryWorkspaceView from '@/views/TrajectoryWorkspaceView.vue'
import {
  convertSessionLog,
  deleteSession,
  fetchDataset,
  importDataset,
} from '@/api/trajectoryApi.js'

vi.mock('@/api/trajectoryApi.js', () => ({
  fetchDataset: vi.fn(),
  importDataset: vi.fn(),
  convertSessionLog: vi.fn(),
  deleteSession: vi.fn(),
}))

function makeDataset() {
  return {
    schemaVersion: '1.0',
    generatedAt: '2026-12-15T11:05:00.000+08:00',
    workspaces: [
      { id: 'ws-1', name: '研发工作区' },
      { id: 'ws-2', name: '快速验证' },
    ],
    sessions: [
      {
        id: 'sess-main',
        workspaceId: 'ws-1',
        title: '排查支付回调超时',
        agent: 'harness',
        model: 'deepseek-chat',
        status: 'success',
        startTime: '2026-12-15T09:30:00.000+08:00',
        endTime: '2026-12-15T09:30:10.000+08:00',
        totalDurationMs: 10000,
        calls: [
          {
            id: 'c-1',
            parentId: null,
            round: 1,
            seq: 1,
            type: 'user',
            name: '用户输入',
            status: 'success',
            startTime: '2026-12-15T09:30:00.000+08:00',
            endTime: '2026-12-15T09:30:00.500+08:00',
            durationMs: 500,
            summary: '用户反馈支付回调超时',
          },
          {
            id: 'c-2',
            parentId: null,
            round: 1,
            seq: 2,
            type: 'llm',
            name: 'deepseek-chat',
            status: 'success',
            startTime: '2026-12-15T09:30:01.000+08:00',
            endTime: '2026-12-15T09:30:04.000+08:00',
            durationMs: 3000,
            summary: '模型分析问题',
          },
          {
            id: 'c-3',
            parentId: 'c-2',
            round: 1,
            seq: 3,
            type: 'tool',
            name: 'read_file',
            status: 'error',
            startTime: '2026-12-15T09:30:04.100+08:00',
            endTime: '2026-12-15T09:30:05.100+08:00',
            durationMs: 1000,
            summary: '读取文件失败',
            error: { code: 'E1', message: '读取失败' },
          },
          {
            id: 'c-4',
            parentId: null,
            round: 2,
            seq: 4,
            type: 'llm',
            name: 'deepseek-chat',
            status: 'success',
            startTime: '2026-12-15T09:30:06.000+08:00',
            endTime: '2026-12-15T09:30:09.500+08:00',
            durationMs: 3500,
            summary: '生成修复方案',
          },
        ],
      },
      {
        id: 'sess-imported',
        workspaceId: 'ws-1',
        source: 'imported',
        title: '导入的会话',
        agent: 'custom',
        model: 'deepseek-chat',
        status: 'success',
        startTime: '2026-12-16T10:00:00.000+08:00',
        endTime: '2026-12-16T10:00:02.000+08:00',
        calls: [
          {
            id: 'c-i-1',
            parentId: null,
            round: 1,
            seq: 1,
            type: 'llm',
            name: 'deepseek-chat',
            status: 'success',
            startTime: '2026-12-16T10:00:00.100+08:00',
            endTime: '2026-12-16T10:00:01.900+08:00',
            durationMs: 1800,
            summary: '导入会话调用',
          },
        ],
      },
      {
        id: 'sess-quick',
        workspaceId: 'ws-2',
        title: '查询天气',
        agent: 'harness',
        model: 'deepseek-chat',
        status: 'running',
        startTime: '2026-12-15T11:00:00.000+08:00',
        endTime: '2026-12-15T11:00:04.000+08:00',
        calls: [
          {
            id: 'c-q-1',
            parentId: null,
            round: 1,
            seq: 1,
            type: 'user',
            name: '用户输入',
            status: 'success',
            startTime: '2026-12-15T11:00:00.000+08:00',
            endTime: '2026-12-15T11:00:00.150+08:00',
            durationMs: 150,
            summary: '北京天气',
          },
        ],
      },
    ],
  }
}

function makeDatasetWithoutImported() {
  const dataset = makeDataset()
  dataset.sessions = dataset.sessions.filter((session) => session.id !== 'sess-imported')
  return dataset
}

let wrapper = null

function mountView() {
  const pinia = createPinia()
  setActivePinia(pinia)
  wrapper = mount(TrajectoryWorkspaceView, {
    global: { plugins: [pinia] },
    attachTo: document.body,
  })
  return wrapper
}

async function settle() {
  await flushPromises()
  await flushPromises()
}

beforeEach(() => {
  vi.clearAllMocks()
  fetchDataset.mockResolvedValue(makeDataset())
})

afterEach(() => {
  if (wrapper) {
    wrapper.unmount()
    wrapper = null
  }
  document.body.innerHTML = ''
})

describe('TrajectoryWorkspaceView', () => {
  it('加载数据集并渲染三栏、统计信息与调用列表', async () => {
    const view = mountView()
    await settle()

    expect(fetchDataset).toHaveBeenCalledTimes(1)
    expect(view.find('aside.app-shell__sidebar').exists()).toBe(true)
    expect(view.find('main.app-shell__main').exists()).toBe(true)
    expect(view.find('aside.app-shell__detail').exists()).toBe(true)
    expect(view.find('h1.stats-bar__title').text()).toBe('排查支付回调超时')
    expect(view.text()).toContain('10.00 秒')
    expect(view.text()).toContain('2 轮')
    expect(view.text()).toContain('4 次')
    expect(view.findAll('[data-call-id]')).toHaveLength(4)
    expect(view.text()).toContain('用户反馈支付回调超时')
    expect(view.find('.detail-panel').text()).toContain('用户输入')
  })

  it('切换会话后刷新统计、列表并重置搜索', async () => {
    const view = mountView()
    await settle()

    const searchInput = view.find('input[type="search"]')
    await searchInput.setValue('生成修复')
    await view.vm.$nextTick()

    const quickButton = view
      .findAll('.session-item__main')
      .find((button) => button.text().includes('查询天气'))
    expect(quickButton).toBeTruthy()
    await quickButton.trigger('click')
    await view.vm.$nextTick()

    expect(view.find('h1.stats-bar__title').text()).toBe('查询天气')
    expect(view.findAll('[data-call-id]')).toHaveLength(1)
    expect(view.find('input[type="search"]').element.value).toBe('')
  })

  it('搜索过滤调用行并可一键清除筛选', async () => {
    const view = mountView()
    await settle()

    await view.find('input[type="search"]').setValue('生成修复')
    await view.vm.$nextTick()

    const rows = view.findAll('[data-call-id]')
    expect(rows).toHaveLength(1)
    expect(rows[0].attributes('data-call-id')).toBe('c-4')
    expect(view.text()).toContain('匹配 1 / 共 4 条')

    const clearButton = view.findAll('button').find((button) => button.text() === '清除筛选')
    expect(clearButton).toBeTruthy()
    await clearButton.trigger('click')
    await view.vm.$nextTick()

    expect(view.findAll('[data-call-id]')).toHaveLength(4)
  })

  it('点击调用行后选中并联动详情面板', async () => {
    const view = mountView()
    await settle()

    const row = view.find('[data-call-id="c-3"]')
    await row.find('button.call-row__select').trigger('click')
    await view.vm.$nextTick()

    expect(row.classes()).toContain('call-row--selected')
    const detail = view.find('.detail-panel')
    expect(detail.text()).toContain('read_file')
    expect(detail.text()).toContain('请求 #3')
    expect(detail.text()).toContain('读取失败')
  })

  it('点击侧边栏导入按钮打开导入弹窗', async () => {
    const view = mountView()
    await settle()

    await view.find('button[aria-label="导入轨迹"]').trigger('click')
    await view.vm.$nextTick()

    const dialog = document.body.querySelector('[role="dialog"]')
    expect(dialog).not.toBeNull()
    expect(dialog.textContent).toContain('导入轨迹')
    expect(dialog.textContent).toContain('拖拽')
  })

  it('删除导入会话需二次确认，确认后调用删除接口并刷新', async () => {
    const view = mountView()
    await settle()

    const deleteButton = view.find('button[aria-label^="删除导入会话"]')
    expect(deleteButton.exists()).toBe(true)
    await deleteButton.trigger('click')
    await view.vm.$nextTick()

    const dialog = document.body.querySelector('[role="dialog"]')
    expect(dialog).not.toBeNull()
    expect(dialog.textContent).toContain('确认删除导入会话「导入的会话」吗？')

    deleteSession.mockResolvedValue({ deleted: true, sessionId: 'sess-imported' })
    fetchDataset.mockResolvedValueOnce(makeDatasetWithoutImported())
    const confirmButton = Array.from(dialog.querySelectorAll('button')).find(
      (button) => button.textContent.trim() === '删除',
    )
    expect(confirmButton).toBeTruthy()
    confirmButton.click()
    await settle()
    await view.vm.$nextTick()

    expect(deleteSession).toHaveBeenCalledWith('sess-imported')
    expect(view.text()).toContain('已删除会话「导入的会话」')
    expect(view.findAll('.session-item__main').some((b) => b.text().includes('导入的会话'))).toBe(
      false,
    )
  })

  it('导入失败时弹窗保持打开且展示后端错误信息', async () => {
    const view = mountView()
    await settle()
    importDataset.mockRejectedValue({
      status: 409,
      code: 'DUPLICATE_SESSION_ID',
      message: '会话 ID 已存在：sess-dup',
      details: [{ path: 'sessions[0].id', message: '会话 ID 与内置示例数据重复' }],
    })

    await view.find('button[aria-label="导入轨迹"]').trigger('click')
    await view.vm.$nextTick()
    const dialog = document.body.querySelector('[role="dialog"]')
    expect(dialog).not.toBeNull()

    const dropzone = dialog.querySelector('.import-dialog__dropzone')
    expect(dropzone).not.toBeNull()
    const payload = {
      schemaVersion: '1.0',
      generatedAt: '2026-12-16T10:00:00.000+08:00',
      workspaces: [{ id: 'ws-dup', name: '重复工作区' }],
      sessions: [
        {
          id: 'sess-dup',
          workspaceId: 'ws-dup',
          title: '重复会话',
          agent: 'custom',
          model: 'deepseek-chat',
          status: 'success',
          startTime: '2026-12-16T09:00:00.000+08:00',
          endTime: '2026-12-16T09:00:02.500+08:00',
          calls: [
            {
              id: 'c-dup',
              parentId: null,
              round: 1,
              seq: 1,
              type: 'llm',
              name: 'deepseek-chat',
              status: 'success',
              startTime: '2026-12-16T09:00:00.100+08:00',
              endTime: '2026-12-16T09:00:02.400+08:00',
              durationMs: 2300,
              summary: '重复会话调用',
            },
          ],
        },
      ],
    }
    const file = {
      name: 'dup.json',
      size: 512,
      text: () => Promise.resolve(JSON.stringify(payload)),
    }
    const dropEvent = new Event('drop', { bubbles: true, cancelable: true })
    Object.defineProperty(dropEvent, 'dataTransfer', { value: { files: [file] } })
    dropzone.dispatchEvent(dropEvent)
    await view.vm.$nextTick()

    const importButton = Array.from(dialog.querySelectorAll('button')).find((button) =>
      button.textContent.includes('导入'),
    )
    expect(importButton).toBeTruthy()
    expect(importButton.disabled).toBe(false)
    importButton.click()
    await settle()
    await view.vm.$nextTick()

    expect(importDataset).toHaveBeenCalledTimes(1)
    expect(document.body.querySelector('[role="dialog"]')).not.toBeNull()
    expect(document.body.textContent).toContain('会话 ID 已存在：sess-dup')
    expect(document.body.textContent).toContain('sessions[0].id')
  })

  it('选择 DSH 日志文件一键转换：调用转换接口、展示结果面板并提示导入成功', async () => {
    const view = mountView()
    await settle()
    const convertedDataset = {
      schemaVersion: '1.0',
      generatedAt: '2026-12-16T10:00:00.000+08:00',
      workspaces: [{ id: 'ws-dsh', name: 'agent_trajectory' }],
      sessions: [
        {
          id: 'sess-conv',
          workspaceId: 'ws-dsh',
          title: '转换会话',
          calls: [{ id: 'c-conv-1' }],
        },
      ],
    }
    convertSessionLog.mockResolvedValue({
      importId: 'imp-9',
      importedCount: 1,
      importedSessionIds: ['sess-conv'],
      importedWorkspaceIds: ['ws-dsh'],
      dataset: convertedDataset,
    })
    fetchDataset.mockResolvedValue(makeDataset())

    await view.find('button[aria-label="导入轨迹"]').trigger('click')
    await view.vm.$nextTick()
    const dialog = document.body.querySelector('[role="dialog"]')
    expect(dialog).not.toBeNull()

    const dropzone = dialog.querySelector('.import-dialog__dropzone')
    const file = { name: 'dsh-session-session-1.zip', size: 1024 }
    const dropEvent = new Event('drop', { bubbles: true, cancelable: true })
    Object.defineProperty(dropEvent, 'dataTransfer', { value: { files: [file] } })
    dropzone.dispatchEvent(dropEvent)
    await view.vm.$nextTick()

    const convertButton = dialog.querySelector('.import-dialog__submit')
    expect(convertButton.textContent.trim()).toBe('转换并导入')
    convertButton.click()
    await settle()
    await view.vm.$nextTick()

    expect(convertSessionLog).toHaveBeenCalledTimes(1)
    expect(convertSessionLog).toHaveBeenCalledWith(file)
    expect(importDataset).not.toHaveBeenCalled()
    expect(document.body.querySelector('.import-dialog__result')).not.toBeNull()
    expect(document.body.textContent).toContain('转换完成')
    expect(view.text()).toContain('已转换并导入 1 个会话')

    document.querySelector('.import-dialog__done').click()
    await view.vm.$nextTick()
    expect(document.body.querySelector('[role="dialog"]')).toBeNull()
  })
})
