import { afterEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import { mount } from '@vue/test-utils'
import SidebarPanel from '@/components/sidebar/SidebarPanel.vue'

let wrapper = null

function makeItem(overrides = {}) {
  return {
    sessionId: 's-1',
    workspaceId: 'ws-1',
    title: '会话一',
    roundCount: 2,
    callCount: 4,
    totalDurationMs: 1500,
    status: 'success',
    startTime: '2026-01-01T00:00:00.000Z',
    relativeTime: '刚刚',
    source: 'sample',
    ...overrides,
  }
}

function makeGroups() {
  return [
    {
      workspace: { id: 'ws-1', name: '示例工作区' },
      sessions: [
        makeItem({ sessionId: 's-1', title: '会话一' }),
        makeItem({
          sessionId: 's-2',
          title: '会话二',
          status: 'failed',
          source: 'imported',
        }),
      ],
    },
    {
      workspace: { id: 'ws-2', name: '另一工作区' },
      sessions: [makeItem({ sessionId: 's-3', workspaceId: 'ws-2', title: '会话三' })],
    },
  ]
}

function mountPanel(props = {}) {
  wrapper = mount(SidebarPanel, {
    props: {
      groups: makeGroups(),
      activeSessionId: null,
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

describe('SidebarPanel', () => {
  it('渲染应用标识、产品名、导入按钮与工作区分组', () => {
    mountPanel()

    expect(wrapper.find('.sidebar-panel__logo').exists()).toBe(true)
    expect(wrapper.find('.sidebar-panel__product-name').text()).toBe('Agent Trajectory Visualizer')
    expect(wrapper.find('.sidebar-panel__import-btn').attributes('aria-label')).toBe('导入轨迹')
    expect(wrapper.find('nav').attributes('aria-label')).toBe('工作区与会话')

    const groups = wrapper.findAll('.workspace-group')
    expect(groups).toHaveLength(2)
    expect(groups[0].find('.workspace-group__name').text()).toBe('示例工作区')
    expect(groups[1].find('.workspace-group__name').text()).toBe('另一工作区')
    expect(wrapper.findAll('.session-item')).toHaveLength(3)
    expect(wrapper.text()).toContain('会话一')
    expect(wrapper.text()).toContain('会话三')
  })

  it('点击导入按钮发出 openImport', async () => {
    mountPanel()

    await wrapper.find('.sidebar-panel__import-btn').trigger('click')

    expect(wrapper.emitted('openImport')).toHaveLength(1)
  })

  it('groups 为空时显示空态与导入引导按钮', async () => {
    mountPanel({ groups: [] })

    expect(wrapper.findAll('.workspace-group')).toHaveLength(0)
    const empty = wrapper.find('.sidebar-panel__empty')
    expect(empty.exists()).toBe(true)
    expect(empty.text()).toContain('暂无会话')

    await wrapper.find('.sidebar-panel__empty-action').trigger('click')
    expect(wrapper.emitted('openImport')).toHaveLength(1)
  })

  it('点击分组头部切换折叠状态并隐藏/显示会话列表', async () => {
    mountPanel()
    const header = wrapper.findAll('.workspace-group__header')[0]
    const list = wrapper.find('#workspace-list-ws-1')

    expect(header.attributes('aria-expanded')).toBe('true')
    expect(list.element.style.display).not.toBe('none')

    await header.trigger('click')
    expect(header.attributes('aria-expanded')).toBe('false')
    expect(list.element.style.display).toBe('none')

    // 折叠第一个分组不影响第二个分组
    const secondList = wrapper.find('#workspace-list-ws-2')
    expect(secondList.element.style.display).not.toBe('none')

    await header.trigger('click')
    expect(header.attributes('aria-expanded')).toBe('true')
    expect(list.element.style.display).not.toBe('none')
  })

  it('透传 selectSession 事件', async () => {
    mountPanel()
    const mains = wrapper.findAll('.session-item__main')

    await mains[1].trigger('click')

    expect(wrapper.emitted('selectSession')).toEqual([['s-2']])
  })

  it('透传 deleteSession 事件（导入会话）', async () => {
    mountPanel()
    const deleteBtn = wrapper.find('.session-item__delete')
    expect(deleteBtn.exists()).toBe(true)

    await deleteBtn.trigger('click')

    expect(wrapper.emitted('deleteSession')).toEqual([['s-2']])
    expect(wrapper.emitted('selectSession')).toBeUndefined()
  })

  it('按 activeSessionId 高亮当前会话', () => {
    mountPanel({ activeSessionId: 's-2' })
    const mains = wrapper.findAll('.session-item__main')

    expect(mains[0].attributes('aria-current')).toBeUndefined()
    expect(mains[1].attributes('aria-current')).toBe('true')
    expect(mains[2].attributes('aria-current')).toBeUndefined()
  })

  it('独立滚动区域为 nav', async () => {
    mountPanel()
    await nextTick()

    const nav = wrapper.find('nav')
    expect(nav.classes()).toContain('sidebar-panel__nav')
  })
})
