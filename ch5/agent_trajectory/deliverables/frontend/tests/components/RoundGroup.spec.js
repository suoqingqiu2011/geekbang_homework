import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import RoundGroup from '@/components/main/RoundGroup.vue'
import CallRow from '@/components/main/CallRow.vue'
import { formatDuration } from '@/domain/format.js'

function makeCall(overrides = {}) {
  const startAt = Date.parse('2026-01-01T02:03:04.567Z')
  return {
    id: 'call-1',
    parentId: null,
    childrenIds: [],
    round: 1,
    turn: 1,
    seq: 1,
    type: 'llm',
    name: 'gpt-4o',
    status: 'success',
    summary: '生成回答',
    startAt,
    endAt: startAt + 3400,
    durationMs: 3400,
    startOffsetMs: 1000,
    offsetRatio: 0.1,
    widthRatio: 0.34,
    depth: 0,
    tokenTotal: 100,
    hasError: false,
    error: null,
    preview: null,
    raw: null,
    timing: null,
    tokenUsage: null,
    ...overrides,
  }
}

function makeGroup(overrides = {}) {
  return {
    round: 2,
    title: '检索资料',
    calls: [
      makeCall({ id: 'call-1', round: 2 }),
      makeCall({ id: 'call-2', round: 2, childrenIds: ['call-3'], seq: 2 }),
    ],
    roundDurationMs: 3400,
    ...overrides,
  }
}

describe('RoundGroup', () => {
  it('渲染轮次标题行（第 N 轮 · 主题）、耗时与调用数', () => {
    const wrapper = mount(RoundGroup, {
      props: { group: makeGroup() },
    })

    const heading = wrapper.find('h2.round-group__title')
    expect(heading.exists()).toBe(true)
    expect(heading.text()).toBe('第 2 轮 · 检索资料')
    expect(wrapper.find('.round-group__duration').text()).toBe(formatDuration(3400))
    expect(wrapper.find('.round-group__count').text()).toBe('2 次调用')
  })

  it('无 title 时不显示分隔点与主题', () => {
    const wrapper = mount(RoundGroup, {
      props: { group: makeGroup({ title: null }) },
    })

    expect(wrapper.find('h2').text()).toBe('第 2 轮')
    expect(wrapper.find('h2').text()).not.toContain('·')
  })

  it('按顺序渲染 CallRow 并正确传递 props', () => {
    const wrapper = mount(RoundGroup, {
      props: {
        group: makeGroup(),
        selectedCallId: 'call-2',
        collapsedIds: ['call-2'],
        showDate: true,
      },
    })

    const rows = wrapper.findAllComponents(CallRow)
    expect(rows.length).toBe(2)

    expect(rows[0].props('call').id).toBe('call-1')
    expect(rows[0].props('selected')).toBe(false)
    expect(rows[0].props('hasChildren')).toBe(false)
    expect(rows[0].props('childCount')).toBe(0)
    expect(rows[0].props('collapsed')).toBe(false)
    expect(rows[0].props('showDate')).toBe(true)

    expect(rows[1].props('call').id).toBe('call-2')
    expect(rows[1].props('selected')).toBe(true)
    expect(rows[1].props('hasChildren')).toBe(true)
    expect(rows[1].props('childCount')).toBe(1)
    expect(rows[1].props('collapsed')).toBe(true)
  })

  it('轮内列表使用 ol[role="list"] 承载调用行', () => {
    const wrapper = mount(RoundGroup, {
      props: { group: makeGroup() },
    })

    const list = wrapper.find('ol.round-group__calls')
    expect(list.exists()).toBe(true)
    expect(list.attributes('role')).toBe('list')
    expect(list.findAll('li').length).toBe(2)
  })

  it('透传 CallRow 的 select 与 toggleCollapse 事件', async () => {
    const wrapper = mount(RoundGroup, {
      props: { group: makeGroup() },
    })

    const rows = wrapper.findAllComponents(CallRow)
    rows[0].vm.$emit('select', 'call-1')
    rows[1].vm.$emit('toggleCollapse', 'call-2')

    expect(wrapper.emitted('select')).toEqual([['call-1']])
    expect(wrapper.emitted('toggleCollapse')).toEqual([['call-2']])
  })

  it('点击真实行按钮时向上发出 select / toggleCollapse', async () => {
    const wrapper = mount(RoundGroup, {
      props: { group: makeGroup() },
    })

    const rows = wrapper.findAllComponents(CallRow)
    await rows[0].find('.call-row__select').trigger('click')
    await rows[1].find('.call-row__toggle').trigger('click')

    expect(wrapper.emitted('select')).toEqual([['call-1']])
    expect(wrapper.emitted('toggleCollapse')).toEqual([['call-2']])
  })

  it('空调用列表显示 0 次调用且不渲染行', () => {
    const wrapper = mount(RoundGroup, {
      props: { group: makeGroup({ calls: [] }) },
    })

    expect(wrapper.find('.round-group__count').text()).toBe('0 次调用')
    expect(wrapper.findAllComponents(CallRow).length).toBe(0)
  })
})
