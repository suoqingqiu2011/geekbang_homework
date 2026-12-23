import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import EmptyState from '@/components/main/EmptyState.vue'

describe('EmptyState', () => {
  it('默认 variant=no-match：显示空态图标、标题、说明与清除筛选主按钮', async () => {
    const wrapper = mount(EmptyState, {
      props: { totalCount: 10 },
    })

    expect(wrapper.find('svg.empty-state__icon').exists()).toBe(true)
    expect(wrapper.find('.empty-state__title').text()).toBe('未找到匹配的调用')
    expect(wrapper.find('.empty-state__desc').text()).toBe(
      '匹配 0 / 共 10 条，可调整关键词或清除筛选条件',
    )

    const button = wrapper.find('.empty-state__action')
    expect(button.text()).toBe('清除筛选')
    expect(button.classes()).toContain('empty-state__action--primary')

    await button.trigger('click')
    expect(wrapper.emitted('clearFilters')).toEqual([[]])
    expect(wrapper.emitted('openImport')).toBeUndefined()
  })

  it('no-match 说明使用 matchedCount 与 totalCount', () => {
    const wrapper = mount(EmptyState, {
      props: {
        variant: 'no-match',
        matchedCount: 0,
        totalCount: 25,
        isFiltered: true,
      },
    })

    expect(wrapper.find('.empty-state__desc').text()).toBe(
      '匹配 0 / 共 25 条，可调整关键词或清除筛选条件',
    )
  })

  it('variant=no-calls：显示引导文案与次按钮「导入轨迹」', async () => {
    const wrapper = mount(EmptyState, {
      props: { variant: 'no-calls' },
    })

    expect(wrapper.find('.empty-state__title').text()).toBe('当前会话暂无调用')
    expect(wrapper.find('.empty-state__desc').text()).toBe('请选择其他会话或导入新的轨迹数据')

    const button = wrapper.find('.empty-state__action')
    expect(button.text()).toBe('导入轨迹')
    expect(button.classes()).toContain('empty-state__action--secondary')

    await button.trigger('click')
    expect(wrapper.emitted('openImport')).toEqual([[]])
    expect(wrapper.emitted('clearFilters')).toBeUndefined()
  })

  it('variant=no-sessions：显示引导文案与主按钮「导入轨迹」', async () => {
    const wrapper = mount(EmptyState, {
      props: { variant: 'no-sessions' },
    })

    expect(wrapper.find('.empty-state__title').text()).toBe('暂无会话')
    expect(wrapper.find('.empty-state__desc').text()).toBe('可导入本地轨迹 JSON 开始分析')

    const button = wrapper.find('.empty-state__action')
    expect(button.text()).toBe('导入轨迹')
    expect(button.classes()).toContain('empty-state__action--primary')

    await button.trigger('click')
    expect(wrapper.emitted('openImport')).toEqual([[]])
    expect(wrapper.emitted('clearFilters')).toBeUndefined()
  })

  it('未知 variant 安全回退为 no-match', () => {
    const wrapper = mount(EmptyState, {
      props: { variant: 'unknown', totalCount: 3 },
    })

    expect(wrapper.find('.empty-state__title').text()).toBe('未找到匹配的调用')
    expect(wrapper.find('.empty-state__action').text()).toBe('清除筛选')
  })
})
