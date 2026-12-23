import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import CallRow from '@/components/main/CallRow.vue'
import { formatDuration, formatOffset, formatTimestamp } from '@/domain/format.js'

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

describe('CallRow', () => {
  it('渲染类型图标、名称、摘要、开始时间、时长、状态与甘特条', () => {
    const call = makeCall()
    const wrapper = mount(CallRow, { props: { call } })

    expect(wrapper.find('li').attributes('role')).toBe('listitem')
    expect(wrapper.find('li').attributes('data-call-id')).toBe('call-1')
    expect(wrapper.find('.type-icon').classes()).toContain('type-icon--llm')

    const name = wrapper.find('.call-row__name')
    expect(name.text()).toBe('gpt-4o')
    expect(name.attributes('title')).toBe('gpt-4o')

    const summary = wrapper.find('.call-row__summary')
    expect(summary.text()).toBe('生成回答')
    expect(summary.attributes('title')).toBe('生成回答')

    expect(wrapper.find('.call-row__time').text()).toBe(formatTimestamp(call.startAt).slice(11))
    expect(wrapper.find('.call-row__duration').text()).toBe('3.40 秒')
    expect(wrapper.find('.call-row__duration').text()).toBe(formatDuration(call.durationMs))

    const badge = wrapper.find('.status-badge')
    expect(badge.exists()).toBe(true)
    expect(badge.attributes('data-scope')).toBe('call')
    expect(badge.text()).toBe('已完成')

    const bar = wrapper.find('.call-row__bar')
    expect(bar.classes()).toContain('call-row__bar--llm')
    expect(bar.attributes('style')).toContain('left: 10%')
    expect(bar.attributes('style')).toContain('width: max(34%, 2px)')
  })

  it('showDate 为真时开始时间显示 MM-DD HH:mm:ss.SSS，否则 HH:mm:ss.SSS', () => {
    const call = makeCall()
    const full = formatTimestamp(call.startAt)

    const noDate = mount(CallRow, { props: { call, showDate: false } })
    const shortText = noDate.find('.call-row__time').text()
    expect(shortText).toBe(full.slice(11))
    expect(shortText).toMatch(/^\d{2}:\d{2}:\d{2}\.\d{3}$/)

    const withDate = mount(CallRow, { props: { call, showDate: true } })
    const longText = withDate.find('.call-row__time').text()
    expect(longText).toBe(full.slice(5))
    expect(longText).toMatch(/^\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}$/)
  })

  it('开始时间 title 含完整时间戳与相对偏移', () => {
    const call = makeCall({ startOffsetMs: 1500 })
    const wrapper = mount(CallRow, { props: { call } })

    const title = wrapper.find('.call-row__time').attributes('title')
    expect(title).toContain(formatTimestamp(call.startAt))
    expect(title).toContain(formatOffset(1500))
  })

  it('无子调用时不渲染展开按钮，仅保留占位', () => {
    const wrapper = mount(CallRow, {
      props: { call: makeCall(), hasChildren: false, childCount: 0 },
    })

    expect(wrapper.find('.call-row__toggle').exists()).toBe(false)
    expect(wrapper.find('.call-row__toggle-placeholder').exists()).toBe(true)
    expect(wrapper.find('.call-row__child-badge').exists()).toBe(false)
  })

  it('有子调用时渲染展开按钮、子调用数量徽标与 aria 状态', () => {
    const wrapper = mount(CallRow, {
      props: {
        call: makeCall({ childrenIds: ['c1', 'c2', 'c3'] }),
        hasChildren: true,
        childCount: 3,
        collapsed: false,
      },
    })

    const toggle = wrapper.find('.call-row__toggle')
    expect(toggle.exists()).toBe(true)
    expect(toggle.attributes('type')).toBe('button')
    expect(toggle.attributes('aria-expanded')).toBe('true')
    expect(toggle.attributes('aria-label')).toBe('折叠 gpt-4o 的子调用')
    expect(wrapper.find('.call-row__child-badge').text()).toBe('子 3')
    expect(toggle.find('.call-row__chevron').classes()).not.toContain('is-collapsed')
  })

  it('折叠状态 aria-expanded="false"、label 为展开且箭头旋转', () => {
    const wrapper = mount(CallRow, {
      props: {
        call: makeCall(),
        hasChildren: true,
        childCount: 2,
        collapsed: true,
      },
    })

    const toggle = wrapper.find('.call-row__toggle')
    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(toggle.attributes('aria-label')).toBe('展开 gpt-4o 的子调用')
    expect(toggle.find('.call-row__chevron').classes()).toContain('is-collapsed')
  })

  it('点击展开按钮仅发出 toggleCollapse，不发出 select', async () => {
    const wrapper = mount(CallRow, {
      props: {
        call: makeCall(),
        hasChildren: true,
        childCount: 1,
      },
    })

    await wrapper.find('.call-row__toggle').trigger('click')

    expect(wrapper.emitted('toggleCollapse')).toEqual([['call-1']])
    expect(wrapper.emitted('select')).toBeUndefined()
  })

  it('点击选中按钮发出 select(call.id)，选中时 aria-current="true" 并高亮', async () => {
    const wrapper = mount(CallRow, {
      props: { call: makeCall(), selected: false },
    })

    const select = wrapper.find('.call-row__select')
    expect(select.attributes('aria-current')).toBeUndefined()
    expect(wrapper.find('li').classes()).not.toContain('call-row--selected')

    await select.trigger('click')
    expect(wrapper.emitted('select')).toEqual([['call-1']])

    await wrapper.setProps({ selected: true })
    expect(wrapper.find('.call-row__select').attributes('aria-current')).toBe('true')
    expect(wrapper.find('li').classes()).toContain('call-row--selected')
  })

  it('durationMs 为 null 时显示 —、2px 占位条并标记缺失', () => {
    const wrapper = mount(CallRow, {
      props: {
        call: makeCall({ durationMs: null, offsetRatio: 0.4, widthRatio: 0 }),
      },
    })

    expect(wrapper.find('.call-row__duration').text()).toBe('—')
    const bar = wrapper.find('.call-row__bar')
    expect(bar.classes()).toContain('is-missing')
    expect(bar.attributes('style')).toContain('left: 40%')
    expect(bar.attributes('style')).toContain('width: 2px')
  })

  it('错误调用显示错误摘要、错误边框与小警示点', () => {
    const wrapper = mount(CallRow, {
      props: {
        call: makeCall({
          status: 'error',
          hasError: true,
          error: { code: 'TIMEOUT', message: '请求超时，请稍后重试' },
        }),
      },
    })

    expect(wrapper.find('li').classes()).toContain('call-row--error')
    const errorText = wrapper.find('.call-row__error-text')
    expect(errorText.text()).toBe('请求超时，请稍后重试')
    expect(errorText.attributes('title')).toBe('请求超时，请稍后重试')
    expect(wrapper.find('.call-row__error-icon').exists()).toBe(true)

    const bar = wrapper.find('.call-row__bar')
    expect(bar.classes()).toContain('is-error')
    expect(bar.find('.call-row__error-dot').exists()).toBe(true)
  })

  it('错误消息缺失时安全显示「调用失败」', () => {
    const wrapper = mount(CallRow, {
      props: {
        call: makeCall({ status: 'error', hasError: true, error: null }),
      },
    })

    expect(wrapper.find('.call-row__error-text').text()).toBe('调用失败')
    expect(wrapper.find('.call-row__error-text').attributes('title')).toBe('调用失败')
    expect(wrapper.text()).not.toContain('undefined')
  })

  it('depth 决定左内边距与嵌套连接线标记', () => {
    const root = mount(CallRow, { props: { call: makeCall({ depth: 0 }) } })
    expect(root.find('li').classes()).not.toContain('call-row--nested')
    expect(root.find('li').attributes('style')).toContain(
      'padding-left: calc(var(--space-3) + var(--space-4) * 0)',
    )

    const nested = mount(CallRow, { props: { call: makeCall({ depth: 2 }) } })
    const li = nested.find('li')
    expect(li.classes()).toContain('call-row--nested')
    expect(li.attributes('style')).toContain('padding-left: calc(var(--space-3) + var(--space-4) * 2)')
    expect(li.attributes('style')).toContain('--call-depth: 2')
  })

  it('tool 类型甘特条带 tool 类名', () => {
    const wrapper = mount(CallRow, {
      props: { call: makeCall({ type: 'tool', name: 'run_shell' }) },
    })

    expect(wrapper.find('.call-row__bar').classes()).toContain('call-row__bar--tool')
    expect(wrapper.find('.type-icon').classes()).toContain('type-icon--tool')
  })

  it('名称与摘要中的 HTML 以纯文本显示，不产生 script/img 元素', () => {
    const wrapper = mount(CallRow, {
      props: {
        call: makeCall({
          name: '<script>alert(1)</script>',
          summary: '<img src=x onerror=alert(1)>',
        }),
      },
    })

    expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.find('.call-row__name').text()).toBe('<script>alert(1)</script>')
    expect(wrapper.find('.call-row__summary').text()).toBe('<img src=x onerror=alert(1)>')
  })
})
