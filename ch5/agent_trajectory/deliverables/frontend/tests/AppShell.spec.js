import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { h } from 'vue'
import AppShell from '@/layouts/AppShell.vue'

function mountShell(props = {}, slots = {}) {
  return mount(AppShell, {
    props: { status: 'ready', ...props },
    slots,
  })
}

describe('AppShell', () => {
  it('ready 状态渲染三个栏位容器与插槽内容', () => {
    const wrapper = mountShell(
      {},
      {
        sidebar: '<div class="test-sidebar">侧边栏内容</div>',
        default: '<div class="test-main">主区内容</div>',
        detail: '<div class="test-detail">详情内容</div>',
      },
    )

    expect(wrapper.find('aside.app-shell__sidebar .test-sidebar').text()).toBe('侧边栏内容')
    expect(wrapper.find('main.app-shell__main .test-main').text()).toBe('主区内容')
    expect(wrapper.find('aside.app-shell__detail .test-detail').text()).toBe('详情内容')
  })

  it('默认插槽暴露详情切换作用域参数并可折叠右栏', async () => {
    const wrapper = mountShell(
      {},
      {
        default: (slotProps) =>
          h(
            'button',
            {
              class: 'toggle-detail',
              type: 'button',
              onClick: slotProps.toggleDetail,
            },
            'toggle',
          ),
        detail: '<div class="test-detail">详情内容</div>',
      },
    )

    expect(wrapper.find('.app-shell').classes()).not.toContain('app-shell--detail-collapsed')
    await wrapper.find('.toggle-detail').trigger('click')
    expect(wrapper.find('.app-shell').classes()).toContain('app-shell--detail-collapsed')
    await wrapper.find('.toggle-detail').trigger('click')
    expect(wrapper.find('.app-shell').classes()).not.toContain('app-shell--detail-collapsed')
  })

  it('loading 状态展示骨架与无障碍文本', () => {
    const wrapper = mountShell({ status: 'loading' })

    expect(wrapper.find('[aria-busy="true"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('正在加载轨迹数据…')
    expect(wrapper.find('.app-shell').exists()).toBe(false)
  })

  it('error 状态展示错误面板、校验明细并可重试', async () => {
    const wrapper = mountShell({
      status: 'error',
      loadError: { status: 0, code: 'NETWORK_ERROR', message: '无法连接后端服务' },
      validationErrors: [{ path: 'sessions[0].id', message: 'id 重复' }],
      validationWarnings: [{ path: 'sessions[0].calls[0].summary', message: '摘要过长' }],
    })

    const panel = wrapper.find('[role="alert"]')
    expect(panel.exists()).toBe(true)
    expect(panel.text()).toContain('轨迹数据加载失败')
    expect(panel.text()).toContain('无法连接后端服务')
    expect(panel.text()).toContain('NETWORK_ERROR')
    expect(panel.text()).toContain('sessions[0].id: id 重复')
    expect(panel.text()).toContain('sessions[0].calls[0].summary: 摘要过长')

    await panel.find('button').trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
  })

  it('empty 状态展示空态并触发导入事件', async () => {
    const wrapper = mountShell({ status: 'empty' })

    expect(wrapper.text()).toContain('暂无可用会话')
    await wrapper.find('button').trigger('click')
    expect(wrapper.emitted('openImport')).toHaveLength(1)
  })
})
