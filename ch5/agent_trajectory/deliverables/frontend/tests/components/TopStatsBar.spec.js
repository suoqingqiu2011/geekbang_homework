import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import TopStatsBar from '@/components/main/TopStatsBar.vue'

function makeSession(overrides = {}) {
  return {
    id: 'session-1',
    title: '示例会话：修复构建失败',
    status: 'success',
    ...overrides,
  }
}

function makeSummary(overrides = {}) {
  return {
    totalDurationMs: 8000,
    roundCount: 3,
    callCount: 12,
    statusCounts: {
      success: 9,
      error: 2,
      cancelled: 1,
      running: 0,
    },
    ...overrides,
  }
}

describe('TopStatsBar', () => {
  it('渲染会话标题（单行省略 + title）、会话状态与统计胶囊', () => {
    const wrapper = mount(TopStatsBar, {
      props: {
        session: makeSession(),
        summary: makeSummary(),
      },
    })

    const title = wrapper.find('h1.stats-bar__title')
    expect(title.exists()).toBe(true)
    expect(title.text()).toBe('示例会话：修复构建失败')
    expect(title.attributes('title')).toBe('示例会话：修复构建失败')

    const badge = wrapper.find('.status-badge')
    expect(badge.exists()).toBe(true)
    expect(badge.attributes('data-scope')).toBe('session')
    expect(badge.text()).toBe('成功')

    const values = wrapper.findAll('.stats-bar__pill-value').map((item) => item.text())
    expect(values).toEqual(['8.00 秒', '3 轮', '12 次'])
    expect(wrapper.text()).toContain('时长')
    expect(wrapper.text()).toContain('轮次')
    expect(wrapper.text()).toContain('调用')

    // 成功 / 失败 + cancelled>0 追加已取消，running=0 不显示
    expect(wrapper.find('.stats-bar__breakdown').text()).toBe('成功 9 · 失败 2 · 已取消 1')
  })

  it('running 大于 0 时追加进行中细分', () => {
    const wrapper = mount(TopStatsBar, {
      props: {
        session: makeSession({ status: 'running' }),
        summary: makeSummary({
          statusCounts: { success: 1, error: 0, cancelled: 0, running: 2 },
        }),
      },
    })

    expect(wrapper.find('.stats-bar__breakdown').text()).toBe('成功 1 · 失败 0 · 进行中 2')
    expect(wrapper.find('.stats-bar__breakdown').text()).not.toContain('已取消')
  })

  it('summary 为 null 时统计数值显示 —，不出现 undefined/null', () => {
    const wrapper = mount(TopStatsBar, {
      props: {
        session: makeSession(),
        summary: null,
      },
    })

    const values = wrapper.findAll('.stats-bar__pill-value').map((item) => item.text())
    expect(values).toEqual(['—', '—', '—'])
    expect(wrapper.find('.stats-bar__breakdown').text()).toBe('—')
    expect(wrapper.text()).not.toContain('undefined')
    expect(wrapper.text()).not.toContain('null')
  })

  it('session 为 null 时标题回退为「未命名会话」且不渲染状态徽标', () => {
    const wrapper = mount(TopStatsBar, {
      props: { session: null },
    })

    expect(wrapper.find('h1').text()).toBe('未命名会话')
    expect(wrapper.find('h1').attributes('title')).toBe('未命名会话')
    expect(wrapper.find('.status-badge').exists()).toBe(false)
  })

  it('搜索框具有可访问属性，输入与清除分别发出 update:searchQuery', async () => {
    const wrapper = mount(TopStatsBar, {
      props: {
        session: makeSession(),
        summary: makeSummary(),
        searchQuery: '',
      },
    })

    const input = wrapper.find('input[type="search"]')
    expect(input.exists()).toBe(true)
    expect(input.attributes('aria-label')).toBe('搜索调用')
    expect(input.attributes('placeholder')).toBe('搜索名称、摘要、ID、类型…')
    expect(wrapper.find('.stats-bar__search-icon').exists()).toBe(true)

    await input.setValue('超时')
    expect(wrapper.emitted('update:searchQuery')).toEqual([['超时']])

    await wrapper.find('.stats-bar__search-clear').trigger('click')
    expect(wrapper.emitted('update:searchQuery')).toEqual([['超时'], ['']])
  })

  it('搜索框回显传入的 searchQuery', () => {
    const wrapper = mount(TopStatsBar, {
      props: {
        session: makeSession(),
        summary: makeSummary(),
        searchQuery: 'gpt',
      },
    })

    expect(wrapper.find('input[type="search"]').element.value).toBe('gpt')
  })

  it('showDetailToggle 为 false 时不渲染详情按钮', () => {
    const wrapper = mount(TopStatsBar, {
      props: {
        session: makeSession(),
        summary: makeSummary(),
        showDetailToggle: false,
      },
    })

    expect(wrapper.find('.stats-bar__detail-toggle').exists()).toBe(false)
  })

  it('showDetailToggle 为 true 时详情按钮绑定 aria-expanded 并发出 toggleDetail', async () => {
    const wrapper = mount(TopStatsBar, {
      props: {
        session: makeSession(),
        summary: makeSummary(),
        showDetailToggle: true,
        detailOpen: true,
      },
    })

    const button = wrapper.find('.stats-bar__detail-toggle')
    expect(button.exists()).toBe(true)
    expect(button.text()).toBe('详情')
    expect(button.attributes('aria-expanded')).toBe('true')

    await button.trigger('click')
    expect(wrapper.emitted('toggleDetail')).toEqual([[]])

    await wrapper.setProps({ detailOpen: false })
    expect(wrapper.find('.stats-bar__detail-toggle').attributes('aria-expanded')).toBe('false')
  })

  it('warningsCount 为 0 时不显示告警徽标；大于 0 时显示条数与 title', () => {
    const none = mount(TopStatsBar, {
      props: {
        session: makeSession(),
        summary: makeSummary(),
        warningsCount: 0,
      },
    })
    expect(none.find('.stats-bar__warnings').exists()).toBe(false)

    const withWarnings = mount(TopStatsBar, {
      props: {
        session: makeSession(),
        summary: makeSummary(),
        warningsCount: 3,
        warningsTitle: 'sessions[0].calls[2].endTime：时间戳无效',
      },
    })
    const badge = withWarnings.find('.stats-bar__warnings')
    expect(badge.exists()).toBe(true)
    expect(badge.text()).toContain('3 条数据告警')
    expect(badge.attributes('title')).toBe('sessions[0].calls[2].endTime：时间戳无效')
  })

  it('未提供 warningsTitle 时使用默认告警 title', () => {
    const wrapper = mount(TopStatsBar, {
      props: {
        session: makeSession(),
        summary: makeSummary(),
        warningsCount: 2,
      },
    })

    expect(wrapper.find('.stats-bar__warnings').attributes('title')).toBe('共 2 条数据校验告警')
  })

  it('会话标题按纯文本输出，不解析 HTML', () => {
    const wrapper = mount(TopStatsBar, {
      props: {
        session: makeSession({ title: '<img src=x onerror=alert(1)>' }),
        summary: makeSummary(),
      },
    })

    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.find('h1').text()).toBe('<img src=x onerror=alert(1)>')
  })
})
