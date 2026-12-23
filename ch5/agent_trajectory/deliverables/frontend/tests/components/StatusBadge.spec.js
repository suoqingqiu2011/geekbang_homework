import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import StatusBadge from '@/components/common/StatusBadge.vue'

describe('StatusBadge', () => {
  it.each([
    ['success', '已完成', 'success'],
    ['error', '失败', 'error'],
    ['cancelled', '已取消', 'cancelled'],
    ['running', '进行中', 'running'],
  ])('scope=call 时 %s 显示「%s」', (status, text, tone) => {
    const wrapper = mount(StatusBadge, { props: { status } })

    expect(wrapper.attributes('data-status')).toBe(status)
    expect(wrapper.attributes('data-scope')).toBe('call')
    expect(wrapper.find('.status-badge__label').text()).toBe(text)
    expect(wrapper.text()).toBe(text)
    expect(wrapper.classes()).toContain(`status-badge--${tone}`)
    expect(wrapper.find('.status-badge__dot').exists()).toBe(true)
  })

  it.each([
    ['success', '成功'],
    ['failed', '失败'],
    ['cancelled', '已取消'],
    ['running', '进行中'],
  ])('scope=session 时 %s 显示「%s」', (status, text) => {
    const wrapper = mount(StatusBadge, { props: { status, scope: 'session' } })

    expect(wrapper.attributes('data-status')).toBe(status)
    expect(wrapper.attributes('data-scope')).toBe('session')
    expect(wrapper.find('.status-badge__label').text()).toBe(text)
    expect(wrapper.text()).toBe(text)
  })

  it('session 的 failed 使用 error 色调', () => {
    const wrapper = mount(StatusBadge, { props: { status: 'failed', scope: 'session' } })

    expect(wrapper.find('.status-badge__label').text()).toBe('失败')
    expect(wrapper.classes()).toContain('status-badge--error')
  })

  it('未知状态回退显示原状态字符串，不出现 undefined', () => {
    const wrapper = mount(StatusBadge, { props: { status: 'paused' } })

    expect(wrapper.find('.status-badge__label').text()).toBe('paused')
    expect(wrapper.text()).toBe('paused')
    expect(wrapper.text()).not.toContain('undefined')
    expect(wrapper.classes()).toContain('status-badge--neutral')
  })

  it('空状态显示兜底文案「未知状态」，不出现 undefined', () => {
    const wrapper = mount(StatusBadge, { props: { status: '' } })

    expect(wrapper.text()).toBe('未知状态')
    expect(wrapper.text()).not.toContain('undefined')
  })

  it('同时包含圆点与文本，不只依赖颜色', () => {
    const wrapper = mount(StatusBadge, { props: { status: 'error' } })

    const dot = wrapper.find('.status-badge__dot')
    expect(dot.exists()).toBe(true)
    expect(dot.attributes('aria-hidden')).toBe('true')
    expect(wrapper.find('.status-badge__label').text()).toBe('失败')
    expect(wrapper.text()).toContain('失败')
  })
})
