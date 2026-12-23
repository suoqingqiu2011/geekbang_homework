import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import TimelineOverview from '@/components/main/TimelineOverview.vue'
import { formatDuration, formatTimestamp } from '@/domain/format.js'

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
    offsetRatio: 0.25,
    widthRatio: 0.5,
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

describe('TimelineOverview', () => {
  it('按固定顺序渲染泳道，并隐藏无调用的泳道', () => {
    const wrapper = mount(TimelineOverview, {
      props: {
        calls: [
          makeCall({ id: 'system-1', type: 'system', offsetRatio: 0.8, widthRatio: 0.1 }),
          makeCall({ id: 'tool-1', type: 'tool', offsetRatio: 0.4, widthRatio: 0.1 }),
          makeCall({ id: 'llm-1', type: 'llm', offsetRatio: 0.2, widthRatio: 0.3 }),
          makeCall({ id: 'user-1', type: 'user', offsetRatio: 0.05, widthRatio: 0.1 }),
        ],
        totalDurationMs: 10000,
      },
    })

    const labels = wrapper.findAll('.timeline__label-text').map((item) => item.text())
    expect(labels).toEqual(['输入', '模型', '工具', '系统'])
    expect(wrapper.findAll('.timeline__lane').length).toBe(4)
  })

  it('仅存在部分类型时只渲染对应泳道', () => {
    const wrapper = mount(TimelineOverview, {
      props: {
        calls: [
          makeCall({ id: 'llm-1', type: 'llm' }),
          makeCall({ id: 'llm-2', type: 'llm', offsetRatio: 0.6, widthRatio: 0.2 }),
        ],
        totalDurationMs: 10000,
      },
    })

    expect(wrapper.findAll('.timeline__lane').length).toBe(1)
    expect(wrapper.find('.timeline__label-text').text()).toBe('模型')
    expect(wrapper.findAll('.timeline__block').length).toBe(2)
  })

  it('calls 为空时不渲染任何泳道', () => {
    const wrapper = mount(TimelineOverview, { props: { calls: [] } })

    expect(wrapper.find('.timeline').exists()).toBe(true)
    expect(wrapper.findAll('.timeline__lane').length).toBe(0)
  })

  it('色块位置与宽度由 offsetRatio/widthRatio 换算为百分比', () => {
    const wrapper = mount(TimelineOverview, {
      props: {
        calls: [
          makeCall({ id: 'call-1', type: 'llm', offsetRatio: 0.25, widthRatio: 0.5 }),
          makeCall({ id: 'call-2', type: 'llm', offsetRatio: 0.1, widthRatio: 0.04 }),
        ],
        totalDurationMs: 10000,
      },
    })

    const blocks = wrapper.findAll('.timeline__block')
    const style1 = blocks[0].attributes('style')
    expect(style1).toContain('left: 25%')
    expect(style1).toContain('width: max(50%, 2px)')

    const style2 = blocks[1].attributes('style')
    expect(style2).toContain('left: 10%')
    expect(style2).toContain('width: max(4%, 2px)')
  })

  it('tool 色块带类型类名，色块为原生 button 且 title/aria-label 含名称、摘要、开始时间与时长', () => {
    const call = makeCall({
      id: 'tool-1',
      type: 'tool',
      name: 'read_file',
      summary: '读取配置文件',
      durationMs: 420,
      offsetRatio: 0.3,
      widthRatio: 0.1,
    })
    const wrapper = mount(TimelineOverview, {
      props: { calls: [call], totalDurationMs: 10000 },
    })

    const block = wrapper.find('.timeline__block')
    expect(block.element.tagName).toBe('BUTTON')
    expect(block.attributes('type')).toBe('button')
    expect(block.classes()).toContain('timeline__block--tool')

    const title = block.attributes('title')
    expect(title).toContain('read_file')
    expect(title).toContain('读取配置文件')
    expect(title).toContain(formatTimestamp(call.startAt))
    expect(title).toContain('420 ms')

    const ariaLabel = block.attributes('aria-label')
    expect(ariaLabel).toContain('read_file')
    expect(ariaLabel).toContain('读取配置文件')
    expect(ariaLabel).toContain(formatTimestamp(call.startAt))
    expect(ariaLabel).toContain('420 ms')
  })

  it('时长缺失时显示 2px 灰色占位条，title 标注「时长缺失」', () => {
    const call = makeCall({
      id: 'missing-1',
      type: 'system',
      durationMs: null,
      offsetRatio: 0.9,
      widthRatio: 0,
    })
    const wrapper = mount(TimelineOverview, {
      props: { calls: [call], totalDurationMs: 10000 },
    })

    const block = wrapper.find('.timeline__block')
    expect(block.classes()).toContain('is-missing')
    expect(block.attributes('style')).toContain('left: 90%')
    expect(block.attributes('style')).toContain('width: 2px')
    expect(block.attributes('title')).toContain('时长缺失')
  })

  it('点击色块发出 select(call.id)', async () => {
    const wrapper = mount(TimelineOverview, {
      props: {
        calls: [
          makeCall({ id: 'call-1' }),
          makeCall({ id: 'call-2', offsetRatio: 0.6, widthRatio: 0.2 }),
        ],
        totalDurationMs: 10000,
      },
    })

    const blocks = wrapper.findAll('.timeline__block')
    await blocks[1].trigger('click')

    expect(wrapper.emitted('select')).toEqual([['call-2']])
  })

  it('选中色块设置 aria-current="true" 与选中类名，未选中不输出 aria-current', () => {
    const wrapper = mount(TimelineOverview, {
      props: {
        calls: [
          makeCall({ id: 'call-1' }),
          makeCall({ id: 'call-2', offsetRatio: 0.6, widthRatio: 0.2 }),
        ],
        totalDurationMs: 10000,
        selectedCallId: 'call-2',
      },
    })

    const blocks = wrapper.findAll('.timeline__block')
    expect(blocks[0].attributes('aria-current')).toBeUndefined()
    expect(blocks[0].classes()).not.toContain('is-selected')

    expect(blocks[1].attributes('aria-current')).toBe('true')
    expect(blocks[1].classes()).toContain('is-selected')
  })

  it('悬停或聚焦显示自定义 tooltip，移出或失焦隐藏', async () => {
    const call = makeCall({
      id: 'call-1',
      type: 'llm',
      name: 'gpt-4o',
      summary: '生成最终答案',
      durationMs: 3400,
    })
    const wrapper = mount(TimelineOverview, {
      props: { calls: [call], totalDurationMs: 10000 },
    })

    expect(wrapper.find('[role="tooltip"]').exists()).toBe(false)

    const block = wrapper.find('.timeline__block')
    await block.trigger('mouseenter')
    const tooltip = wrapper.find('[role="tooltip"]')
    expect(tooltip.exists()).toBe(true)
    expect(tooltip.text()).toContain('gpt-4o')
    expect(tooltip.text()).toContain('生成最终答案')
    expect(tooltip.text()).toContain(formatTimestamp(call.startAt))
    expect(tooltip.text()).toContain(formatDuration(call.durationMs))

    await block.trigger('mouseleave')
    expect(wrapper.find('[role="tooltip"]').exists()).toBe(false)

    await block.trigger('focus')
    expect(wrapper.find('[role="tooltip"]').exists()).toBe(true)

    await block.trigger('blur')
    expect(wrapper.find('[role="tooltip"]').exists()).toBe(false)
  })

  it('容器 aria-label 含总运行时长', () => {
    const wrapper = mount(TimelineOverview, {
      props: { calls: [], totalDurationMs: 8000 },
    })

    expect(wrapper.find('.timeline').attributes('aria-label')).toBe('时间概览，总运行时长 8.00 秒')
  })
})
