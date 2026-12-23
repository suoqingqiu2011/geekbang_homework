import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import SessionItem from '@/components/sidebar/SessionItem.vue'

let wrapper = null

function makeItem(overrides = {}) {
  return {
    sessionId: 's-1',
    workspaceId: 'ws-1',
    title: '分析登录失败原因',
    roundCount: 3,
    callCount: 5,
    totalDurationMs: 1500,
    status: 'success',
    startTime: '2026-01-01T00:00:00.000Z',
    relativeTime: '5 分钟前',
    source: 'sample',
    ...overrides,
  }
}

function mountItem(props = {}) {
  wrapper = mount(SessionItem, {
    props: {
      item: makeItem(),
      active: false,
      ...props,
    },
  })
  return wrapper
}

afterEach(() => {
  if (wrapper) {
    wrapper.unmount()
    wrapper = null
  }
})

describe('SessionItem', () => {
  it('渲染元信息文本与相对时间', () => {
    mountItem()

    expect(wrapper.find('.session-item__meta-text').text()).toBe('3 轮 · 5 次调用 · 1.50 秒')
    expect(wrapper.find('.session-item__time').text()).toBe('5 分钟前')
  })

  it('渲染会话标题与完整 title 属性', () => {
    mountItem({ item: makeItem({ title: '一个非常长的会话标题' }) })

    const title = wrapper.find('.session-item__title')
    expect(title.text()).toBe('一个非常长的会话标题')
    expect(title.attributes('title')).toBe('一个非常长的会话标题')
  })

  it.each([
    ['success', '成功', 'session-item__dot--success'],
    ['failed', '失败', 'session-item__dot--failed'],
    ['cancelled', '已取消', 'session-item__dot--cancelled'],
    ['running', '进行中', 'session-item__dot--running'],
  ])('状态 %s 渲染对应圆点类与无障碍文案', (status, label, dotClass) => {
    mountItem({ item: makeItem({ status }) })

    const dot = wrapper.find('.session-item__dot')
    expect(dot.classes()).toContain(dotClass)

    const statusEl = wrapper.find('.session-item__status')
    expect(statusEl.attributes('title')).toBe(`状态：${label}`)
    expect(statusEl.find('.sr-only').text()).toBe(`状态：${label}`)
  })

  it('示例来源显示「示例」灰底徽标且不渲染删除按钮', () => {
    mountItem({ item: makeItem({ source: 'sample' }) })

    const badge = wrapper.find('.session-item__source')
    expect(badge.text()).toBe('示例')
    expect(badge.classes()).toContain('session-item__source--sample')
    expect(wrapper.find('.session-item__delete').exists()).toBe(false)
  })

  it('导入来源显示「本地导入」蓝底徽标并渲染删除按钮', () => {
    mountItem({ item: makeItem({ source: 'imported', title: '我的导入会话' }) })

    const badge = wrapper.find('.session-item__source')
    expect(badge.text()).toBe('本地导入')
    expect(badge.classes()).toContain('session-item__source--imported')

    const deleteBtn = wrapper.find('.session-item__delete')
    expect(deleteBtn.exists()).toBe(true)
    expect(deleteBtn.attributes('aria-label')).toBe('删除导入会话 我的导入会话')
  })

  it('active 为 true 时设置 aria-current 与高亮类', () => {
    mountItem({ active: true })

    expect(wrapper.find('li').classes()).toContain('session-item--active')
    expect(wrapper.find('.session-item__main').attributes('aria-current')).toBe('true')
  })

  it('active 为 false 时不设置 aria-current', () => {
    mountItem({ active: false })

    expect(wrapper.find('li').classes()).not.toContain('session-item--active')
    expect(wrapper.find('.session-item__main').attributes('aria-current')).toBeUndefined()
  })

  it('点击主体发出 select(sessionId)', async () => {
    mountItem()

    await wrapper.find('.session-item__main').trigger('click')

    expect(wrapper.emitted('select')).toEqual([['s-1']])
  })

  it('点击删除按钮只发出 delete(sessionId)，不触发 select', async () => {
    mountItem({ item: makeItem({ source: 'imported' }) })

    await wrapper.find('.session-item__delete').trigger('click')

    expect(wrapper.emitted('delete')).toEqual([['s-1']])
    expect(wrapper.emitted('select')).toBeUndefined()
  })
})
