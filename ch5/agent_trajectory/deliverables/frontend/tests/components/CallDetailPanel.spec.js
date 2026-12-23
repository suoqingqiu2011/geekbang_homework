import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import CallDetailPanel from '@/components/detail/CallDetailPanel.vue'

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
    preview: '纯文本预览',
    raw: { id: 'call-llm-1', ok: true },
    timing: {
      timeToFirstTokenMs: 320,
      generationMs: 800,
      throughputTokPerSec: 42.5,
    },
    tokenUsage: { input: 100, output: 50, total: 150 },
    ...overrides,
  }
}

// v-show 通过内联 display 控制显隐；jsdom 的 getComputedStyle 对二次变更存在缓存，直接断言内联样式
function panelShown(wrapper, key) {
  const panel = wrapper.find('#detail-panel-' + key)
  return panel.exists() && panel.element.style.display !== 'none'
}

describe('CallDetailPanel', () => {
  it('未选中调用时显示占位态，不渲染标签栏', () => {
    const wrapper = mount(CallDetailPanel)

    const placeholder = wrapper.find('.detail-panel__placeholder')
    expect(placeholder.exists()).toBe(true)
    expect(placeholder.find('svg').exists()).toBe(true)
    expect(placeholder.text()).toContain('未选中调用')
    expect(placeholder.text()).toContain('在中间列表或时间概览中选择一条调用查看详情')
    expect(wrapper.find('[role="tablist"]').exists()).toBe(false)
    expect(wrapper.find('[role="tabpanel"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('undefined')
    expect(wrapper.text()).not.toContain('null')
  })

  it('选中调用时渲染头部、状态、序号摘要与三个标签页', () => {
    const call = makeCall()
    const wrapper = mount(CallDetailPanel, { props: { call } })

    const header = wrapper.find('.detail-panel__header')
    expect(header.exists()).toBe(true)
    expect(header.find('svg.type-icon').exists()).toBe(true)
    const name = header.find('.detail-panel__name')
    expect(name.text()).toBe('gpt-4o')
    expect(name.attributes('title')).toBe('gpt-4o')
    expect(header.text()).toContain('已完成')
    expect(header.find('.status-badge').attributes('data-scope')).toBe('call')
    expect(header.find('.detail-panel__seq').text()).toBe('第 1 轮 · 第 2 步')

    const closeButton = header.find('.detail-panel__close')
    expect(closeButton.exists()).toBe(true)
    expect(closeButton.attributes('aria-label')).toBe('关闭详情面板')

    expect(wrapper.find('[role="tablist"]').attributes('aria-label')).toBe('调用详情标签')
    expect(wrapper.findAll('[role="tab"]')).toHaveLength(3)

    const overviewPanel = wrapper.find('#detail-panel-overview')
    expect(overviewPanel.exists()).toBe(true)
    expect(overviewPanel.attributes('role')).toBe('tabpanel')
    expect(overviewPanel.attributes('aria-labelledby')).toBe('detail-tab-overview')
    expect(panelShown(wrapper, 'overview')).toBe(true)
    expect(overviewPanel.text()).toContain('基础信息')

    const previewPanel = wrapper.find('#detail-panel-preview')
    expect(previewPanel.attributes('aria-labelledby')).toBe('detail-tab-preview')
    expect(panelShown(wrapper, 'preview')).toBe(false)

    const rawPanel = wrapper.find('#detail-panel-raw')
    expect(rawPanel.attributes('aria-labelledby')).toBe('detail-tab-raw')
    expect(panelShown(wrapper, 'raw')).toBe(false)
  })

  it('turn 缺失时头部序号摘要回退使用 seq', () => {
    const call = makeCall({ turn: null, seq: 9 })
    const wrapper = mount(CallDetailPanel, { props: { call } })

    expect(wrapper.find('.detail-panel__seq').text()).toBe('第 1 轮 · 第 9 步')
  })

  it('点击标签切换面板显隐', async () => {
    const call = makeCall()
    const wrapper = mount(CallDetailPanel, { props: { call } })

    await wrapper.find('#detail-tab-preview').trigger('click')
    expect(panelShown(wrapper, 'preview')).toBe(true)
    expect(panelShown(wrapper, 'overview')).toBe(false)
    expect(wrapper.find('#detail-panel-preview').text()).toContain('纯文本预览')

    await wrapper.find('#detail-tab-raw').trigger('click')
    expect(panelShown(wrapper, 'raw')).toBe(true)
    expect(panelShown(wrapper, 'preview')).toBe(false)
    expect(wrapper.find('#detail-panel-raw').text()).toContain('"ok": true')
  })

  it('切换调用时保持当前激活标签页', async () => {
    const wrapper = mount(CallDetailPanel, { props: { call: makeCall() } })

    await wrapper.find('#detail-tab-preview').trigger('click')
    expect(wrapper.find('#detail-tab-preview').attributes('aria-selected')).toBe('true')

    const nextCall = makeCall({ id: 'call-llm-2', name: 'claude', preview: '新的预览' })
    await wrapper.setProps({ call: nextCall })

    expect(wrapper.find('.detail-panel__name').text()).toBe('claude')
    expect(wrapper.find('#detail-tab-preview').attributes('aria-selected')).toBe('true')
    expect(panelShown(wrapper, 'preview')).toBe(true)
    expect(wrapper.find('#detail-panel-preview').text()).toContain('新的预览')
    expect(panelShown(wrapper, 'overview')).toBe(false)
  })

  it('点击关闭按钮发出 close', async () => {
    const wrapper = mount(CallDetailPanel, { props: { call: makeCall() } })

    await wrapper.find('.detail-panel__close').trigger('click')
    expect(wrapper.emitted('close')).toHaveLength(1)
  })

  it('父子调用按钮的 select 事件透传', async () => {
    const call = makeCall()
    const parent = makeCall({ id: 'call-user-0', type: 'user', name: '用户输入', seq: 1 })
    const child = makeCall({ id: 'call-tool-1', type: 'tool', name: 'search', seq: 18 })
    const wrapper = mount(CallDetailPanel, {
      props: { call, parent, children: [child] },
    })

    await wrapper.find('.overview-link--parent').trigger('click')
    await wrapper.find('.overview-link--child').trigger('click')

    expect(wrapper.emitted('select')).toEqual([['call-user-0'], ['call-tool-1']])
  })
})
