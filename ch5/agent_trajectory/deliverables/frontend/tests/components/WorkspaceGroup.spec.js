import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import WorkspaceGroup from '@/components/sidebar/WorkspaceGroup.vue'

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

function mountGroup(props = {}) {
  wrapper = mount(WorkspaceGroup, {
    props: {
      workspace: { id: 'ws-1', name: '示例工作区' },
      sessions: [
        makeItem({ sessionId: 's-1', title: '会话一' }),
        makeItem({ sessionId: 's-2', title: '会话二', source: 'imported' }),
      ],
      activeSessionId: null,
      collapsed: false,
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

describe('WorkspaceGroup', () => {
  it('渲染工作区名称、完整标题 title 与会话数量徽标', () => {
    mountGroup()

    const name = wrapper.find('.workspace-group__name')
    expect(name.text()).toBe('示例工作区')
    expect(name.attributes('title')).toBe('示例工作区')

    expect(wrapper.find('.workspace-group__count').text()).toBe('2')
    expect(wrapper.findAll('.session-item')).toHaveLength(2)
  })

  it('分组头部设置 aria-expanded 与 aria-controls，指向列表 id', () => {
    mountGroup()

    const header = wrapper.find('.workspace-group__header')
    expect(header.element.tagName).toBe('BUTTON')
    expect(header.attributes('aria-expanded')).toBe('true')
    expect(header.attributes('aria-controls')).toBe('workspace-list-ws-1')

    const list = wrapper.find('ul#workspace-list-ws-1')
    expect(list.exists()).toBe(true)
    expect(list.findAll('.session-item')).toHaveLength(2)
  })

  it('collapsed 为 true 时 aria-expanded=false、chevron 旋转且列表隐藏', () => {
    mountGroup({ collapsed: true })

    const header = wrapper.find('.workspace-group__header')
    expect(header.attributes('aria-expanded')).toBe('false')
    expect(wrapper.find('.workspace-group__chevron').classes()).toContain(
      'workspace-group__chevron--collapsed'
    )

    const list = wrapper.find('#workspace-list-ws-1')
    expect(list.element.style.display).toBe('none')
  })

  it('点击分组头部发出 toggle(workspaceId)', async () => {
    mountGroup({ workspace: { id: 'ws-2', name: '工作区二' } })

    await wrapper.find('.workspace-group__header').trigger('click')

    expect(wrapper.emitted('toggle')).toEqual([['ws-2']])
  })

  it('透传 selectSession 与 deleteSession 事件', async () => {
    mountGroup()
    const mains = wrapper.findAll('.session-item__main')

    await mains[0].trigger('click')
    expect(wrapper.emitted('selectSession')).toEqual([['s-1']])

    await wrapper.find('.session-item__delete').trigger('click')
    expect(wrapper.emitted('deleteSession')).toEqual([['s-2']])
  })

  it('按 activeSessionId 标记当前会话项', () => {
    mountGroup({ activeSessionId: 's-2' })
    const mains = wrapper.findAll('.session-item__main')

    expect(mains[0].attributes('aria-current')).toBeUndefined()
    expect(mains[1].attributes('aria-current')).toBe('true')
  })

  it('导入虚拟分组 __imported__ 使用导入图标类，普通工作区使用工作区图标类', () => {
    mountGroup({ workspace: { id: '__imported__', name: '本地导入' } })

    expect(wrapper.find('.workspace-group__icon--imported').exists()).toBe(true)
    expect(wrapper.find('.workspace-group__icon--workspace').exists()).toBe(false)

    wrapper.unmount()
    wrapper = null
    mountGroup()

    expect(wrapper.find('.workspace-group__icon--workspace').exists()).toBe(true)
    expect(wrapper.find('.workspace-group__icon--imported').exists()).toBe(false)
  })
})
