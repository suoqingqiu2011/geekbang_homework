import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import OverviewTab from '@/components/detail/OverviewTab.vue'
import {
  formatDuration,
  formatThroughput,
  formatTimestamp,
  formatToken,
} from '@/domain/format.js'

function makeCall(overrides = {}) {
  return {
    id: 'call-llm-1',
    parentId: null,
    childrenIds: [],
    round: 1,
    turn: 2,
    seq: 17,
    type: 'llm',
    name: 'gpt-4o',
    status: 'success',
    summary: '生成回复',
    startAt: Date.UTC(2026, 0, 1, 0, 0, 0, 0),
    endAt: Date.UTC(2026, 0, 1, 0, 0, 1, 234),
    durationMs: 1234,
    startOffsetMs: 0,
    offsetRatio: 0,
    widthRatio: 0.1,
    depth: 0,
    tokenTotal: 150,
    hasError: false,
    error: null,
    preview: null,
    raw: null,
    timing: {
      timeToFirstTokenMs: 320,
      generationMs: 800,
      throughputTokPerSec: 42.5,
    },
    tokenUsage: { input: 100, output: 50, total: 150 },
    ...overrides,
  }
}

function findRow(wrapper, label) {
  return wrapper
    .findAll('.overview-row')
    .find((row) => row.find('.overview-row__label').text() === label)
}

describe('OverviewTab', () => {
  it('展示基础信息：来源、状态、Token、类型与模型', () => {
    const call = makeCall()
    const wrapper = mount(OverviewTab, { props: { call } })

    const source = findRow(wrapper, '来源')
    expect(source).toBeTruthy()
    expect(source.find('.overview-row__value').text()).toContain('请求 #17')
    expect(source.find('.overview-row__value').text()).toContain('第 1 轮')
    expect(source.find('.overview-row__value').text()).toContain('第 2 步')

    const status = findRow(wrapper, '状态')
    expect(status.find('.status-badge').exists()).toBe(true)
    expect(status.text()).toContain('已完成')

    const token = findRow(wrapper, 'Token')
    expect(token.find('.overview-row__main').text()).toBe(formatToken(150))
    expect(token.text()).toContain('输入 100 tok · 输出 50 tok')

    const type = findRow(wrapper, '类型')
    expect(type.find('svg.type-icon').exists()).toBe(true)
    expect(type.text()).toContain('模型')

    const name = findRow(wrapper, '模型')
    expect(name).toBeTruthy()
    expect(name.find('.overview-row__value').text()).toBe('gpt-4o')
  })

  it('按类型动态显示名称标签，turn 缺失时来源不显示步数', () => {
    const toolCall = makeCall({ type: 'tool', name: 'search', turn: null, seq: 5 })
    const wrapper = mount(OverviewTab, { props: { call: toolCall } })

    expect(findRow(wrapper, '工具')).toBeTruthy()
    expect(findRow(wrapper, '工具').find('.overview-row__value').text()).toBe('search')
    expect(findRow(wrapper, '类型').text()).toContain('工具')

    const source = findRow(wrapper, '来源')
    expect(source.find('.overview-row__value').text()).toContain('第 1 轮')
    expect(source.find('.overview-row__value').text()).not.toContain('步')
  })

  it('请求计时五项齐全且值使用等宽字体', () => {
    const call = makeCall()
    const wrapper = mount(OverviewTab, { props: { call } })

    expect(findRow(wrapper, '开始时间').find('.overview-mono').text()).toBe(
      formatTimestamp(call.startAt)
    )
    expect(findRow(wrapper, '总时长').find('.overview-mono').text()).toBe(formatDuration(1234))
    expect(findRow(wrapper, '首 token 延迟').find('.overview-mono').text()).toBe(
      formatDuration(320)
    )
    expect(findRow(wrapper, '生成耗时').find('.overview-mono').text()).toBe(formatDuration(800))
    expect(findRow(wrapper, '吞吐量').find('.overview-mono').text()).toBe(formatThroughput(42.5))
  })

  it('缺失字段统一显示 —，不出现 undefined/null', () => {
    const call = makeCall({
      startAt: null,
      durationMs: null,
      timing: null,
      tokenUsage: null,
      turn: null,
    })
    const wrapper = mount(OverviewTab, { props: { call } })

    expect(findRow(wrapper, 'Token').find('.overview-row__main').text()).toBe('—')
    expect(findRow(wrapper, '开始时间').find('.overview-row__value').text()).toBe('—')
    expect(findRow(wrapper, '总时长').find('.overview-row__value').text()).toBe('—')
    expect(findRow(wrapper, '首 token 延迟').find('.overview-row__value').text()).toBe('—')
    expect(findRow(wrapper, '生成耗时').find('.overview-row__value').text()).toBe('—')
    expect(findRow(wrapper, '吞吐量').find('.overview-row__value').text()).toBe('—')

    const text = wrapper.text()
    expect(text).not.toContain('undefined')
    expect(text).not.toContain('null')
  })

  it('timing 存在但子字段缺失时对应项显示 —', () => {
    const call = makeCall({
      timing: { timeToFirstTokenMs: null, generationMs: 500, throughputTokPerSec: null },
    })
    const wrapper = mount(OverviewTab, { props: { call } })

    expect(findRow(wrapper, '首 token 延迟').find('.overview-row__value').text()).toBe('—')
    expect(findRow(wrapper, '生成耗时').find('.overview-row__value').text()).toBe('500 ms')
    expect(findRow(wrapper, '吞吐量').find('.overview-row__value').text()).toBe('—')
  })

  it('父调用非空时渲染可点击按钮并发出 select；为空时显示 —', async () => {
    const call = makeCall()
    const empty = mount(OverviewTab, { props: { call, parent: null } })
    expect(findRow(empty, '父调用').find('.overview-row__value').text()).toBe('—')
    expect(findRow(empty, '父调用').find('button').exists()).toBe(false)

    const parent = makeCall({ id: 'call-user-0', type: 'user', name: '用户输入', seq: 1 })
    const wrapper = mount(OverviewTab, { props: { call, parent } })
    const button = findRow(wrapper, '父调用').find('.overview-link--parent')

    expect(button.exists()).toBe(true)
    expect(button.text()).toContain('用户输入')
    expect(button.text()).toContain('#1')
    expect(button.find('svg.type-icon').exists()).toBe(true)

    await button.trigger('click')
    expect(wrapper.emitted('select')).toEqual([['call-user-0']])
  })

  it('子调用逐条渲染可点击按钮并发出 select；为空时显示「无子调用」', async () => {
    const call = makeCall()
    const empty = mount(OverviewTab, { props: { call, children: [] } })
    expect(findRow(empty, '子调用').find('.overview-row__value').text()).toBe('无子调用')

    const childA = makeCall({ id: 'call-tool-1', type: 'tool', name: 'search', seq: 18, status: 'success' })
    const childB = makeCall({ id: 'call-tool-2', type: 'tool', name: 'fetch', seq: 19, status: 'error' })
    const wrapper = mount(OverviewTab, { props: { call, children: [childA, childB] } })
    const buttons = findRow(wrapper, '子调用').findAll('.overview-link--child')

    expect(buttons).toHaveLength(2)
    expect(buttons[0].text()).toContain('search')
    expect(buttons[0].text()).toContain('#18')
    expect(buttons[0].text()).toContain('已完成')
    expect(buttons[1].text()).toContain('fetch')
    expect(buttons[1].text()).toContain('失败')
    expect(buttons[1].text()).toContain('#19')

    await buttons[1].trigger('click')
    expect(wrapper.emitted('select')).toEqual([['call-tool-2']])
  })

  it('错误调用渲染独立警示区块并完整展示错误码、消息与详情', () => {
    const call = makeCall({
      status: 'error',
      hasError: true,
      error: { code: 'E_RATE_LIMIT', message: '请求过于频繁', detail: 'retry after 3s' },
    })
    const wrapper = mount(OverviewTab, { props: { call } })
    const alert = wrapper.find('[role="alert"]')

    expect(alert.exists()).toBe(true)
    expect(alert.attributes('aria-label')).toBe('错误信息')
    expect(alert.text()).toContain('E_RATE_LIMIT')
    expect(alert.text()).toContain('请求过于频繁')
    expect(alert.text()).toContain('retry after 3s')
  })

  it('error 缺失但状态为 error 时安全显示「未知错误」', () => {
    const call = makeCall({ status: 'error', hasError: true, error: null })
    const wrapper = mount(OverviewTab, { props: { call } })
    const alert = wrapper.find('[role="alert"]')

    expect(alert.exists()).toBe(true)
    expect(alert.text()).toContain('未知错误')
    expect(wrapper.text()).not.toContain('undefined')
    expect(wrapper.text()).not.toContain('null')
  })

  it('无错误时不渲染警示区块', () => {
    const wrapper = mount(OverviewTab, { props: { call: makeCall() } })
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })
})
