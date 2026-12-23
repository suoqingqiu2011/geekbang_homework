import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import DetailTabs from '@/components/detail/DetailTabs.vue'

const TABS = [
  { key: 'overview', label: '概述' },
  { key: 'preview', label: '预览' },
  { key: 'raw', label: '原始内容' },
]

const wrappers = []

function mountTabs(props = {}) {
  const wrapper = mount(DetailTabs, {
    props: { modelValue: 'overview', tabs: TABS, ...props },
    attachTo: document.body,
  })
  wrappers.push(wrapper)
  return wrapper
}

afterEach(() => {
  while (wrappers.length > 0) {
    wrappers.pop().unmount()
  }
  document.body.innerHTML = ''
})

describe('DetailTabs', () => {
  it('渲染 tablist 与三个 tab 的 ARIA 属性与 roving tabindex', () => {
    const wrapper = mountTabs()
    const tablist = wrapper.find('[role="tablist"]')

    expect(tablist.exists()).toBe(true)
    expect(tablist.attributes('aria-label')).toBe('调用详情标签')

    const tabs = wrapper.findAll('[role="tab"]')
    expect(tabs).toHaveLength(3)

    expect(tabs[0].attributes('id')).toBe('detail-tab-overview')
    expect(tabs[0].attributes('aria-selected')).toBe('true')
    expect(tabs[0].attributes('aria-controls')).toBe('detail-panel-overview')
    expect(tabs[0].attributes('tabindex')).toBe('0')
    expect(tabs[0].text()).toBe('概述')
    expect(tabs[0].classes()).toContain('detail-tabs__tab--active')

    expect(tabs[1].attributes('id')).toBe('detail-tab-preview')
    expect(tabs[1].attributes('aria-selected')).toBe('false')
    expect(tabs[1].attributes('aria-controls')).toBe('detail-panel-preview')
    expect(tabs[1].attributes('tabindex')).toBe('-1')
    expect(tabs[1].text()).toBe('预览')
    expect(tabs[1].classes()).not.toContain('detail-tabs__tab--active')

    expect(tabs[2].attributes('id')).toBe('detail-tab-raw')
    expect(tabs[2].attributes('aria-selected')).toBe('false')
    expect(tabs[2].attributes('aria-controls')).toBe('detail-panel-raw')
    expect(tabs[2].attributes('tabindex')).toBe('-1')
    expect(tabs[2].text()).toBe('原始内容')
  })

  it('根据 modelValue 标记激活标签', () => {
    const wrapper = mountTabs({ modelValue: 'raw' })
    const tabs = wrapper.findAll('[role="tab"]')

    expect(tabs[0].attributes('aria-selected')).toBe('false')
    expect(tabs[1].attributes('aria-selected')).toBe('false')
    expect(tabs[2].attributes('aria-selected')).toBe('true')
    expect(tabs[2].attributes('tabindex')).toBe('0')
    expect(tabs[0].attributes('tabindex')).toBe('-1')
    expect(tabs[2].classes()).toContain('detail-tabs__tab--active')
  })

  it('点击标签发出 update:modelValue', async () => {
    const wrapper = mountTabs()
    const tabs = wrapper.findAll('[role="tab"]')

    await tabs[1].trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([['preview']])

    await tabs[2].trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([['preview'], ['raw']])
  })

  it('→/← 循环切换并聚焦新激活标签', async () => {
    const wrapper = mountTabs()
    const tabs = wrapper.findAll('[role="tab"]')

    await tabs[0].trigger('keydown', { key: 'ArrowRight' })
    await nextTick()
    expect(wrapper.emitted('update:modelValue')).toEqual([['preview']])
    expect(document.activeElement).toBe(tabs[1].element)

    await tabs[1].trigger('keydown', { key: 'ArrowRight' })
    await nextTick()
    expect(wrapper.emitted('update:modelValue')).toEqual([['preview'], ['raw']])
    expect(document.activeElement).toBe(tabs[2].element)

    // 末尾再按 → 循环回首项
    await tabs[2].trigger('keydown', { key: 'ArrowRight' })
    await nextTick()
    expect(wrapper.emitted('update:modelValue')).toEqual([['preview'], ['raw'], ['overview']])
    expect(document.activeElement).toBe(tabs[0].element)

    // 首项按 ← 循环到末项
    await tabs[0].trigger('keydown', { key: 'ArrowLeft' })
    await nextTick()
    expect(wrapper.emitted('update:modelValue')).toEqual([
      ['preview'],
      ['raw'],
      ['overview'],
      ['raw'],
    ])
    expect(document.activeElement).toBe(tabs[2].element)
  })

  it('Home/End 跳到首尾并聚焦对应标签', async () => {
    const wrapper = mountTabs({ modelValue: 'preview' })
    const tabs = wrapper.findAll('[role="tab"]')

    await tabs[1].trigger('keydown', { key: 'Home' })
    await nextTick()
    expect(wrapper.emitted('update:modelValue')).toEqual([['overview']])
    expect(document.activeElement).toBe(tabs[0].element)

    await tabs[0].trigger('keydown', { key: 'End' })
    await nextTick()
    expect(wrapper.emitted('update:modelValue')).toEqual([['overview'], ['raw']])
    expect(document.activeElement).toBe(tabs[2].element)
  })

  it('其他按键不触发切换', async () => {
    const wrapper = mountTabs()
    const tabs = wrapper.findAll('[role="tab"]')

    await tabs[0].trigger('keydown', { key: 'ArrowDown' })
    await tabs[0].trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
  })
})
