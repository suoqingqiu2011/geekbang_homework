import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import FilterBar from '@/components/main/FilterBar.vue'

function findChip(wrapper, label) {
  const chip = wrapper.findAll('.filter-chip').find((item) => item.text().includes(label))
  if (!chip) throw new Error(`未找到 chip：${label}`)
  return chip
}

describe('FilterBar', () => {
  it('渲染类型与状态 chips，默认 aria-pressed 为 false', () => {
    const wrapper = mount(FilterBar)
    const chips = wrapper.findAll('.filter-chip')

    expect(chips.length).toBe(8)
    const labels = chips.map((chip) => chip.find('.filter-chip__label').text())
    expect(labels).toEqual(['输入', '模型', '工具', '系统', '已完成', '失败', '已取消', '进行中'])
    chips.forEach((chip) => {
      expect(chip.attributes('aria-pressed')).toBe('false')
      expect(chip.find('.filter-chip__dot').exists()).toBe(true)
      expect(chip.find('.filter-chip__check').exists()).toBe(false)
    })
  })

  it('已选中的 chips 设置 aria-pressed="true" 并显示勾选图标', () => {
    const wrapper = mount(FilterBar, {
      props: {
        typeFilters: ['user', 'tool'],
        statusFilters: ['error'],
      },
    })

    const userChip = findChip(wrapper, '输入')
    expect(userChip.attributes('aria-pressed')).toBe('true')
    expect(userChip.classes()).toContain('is-active')
    expect(userChip.find('.filter-chip__check').exists()).toBe(true)

    const toolChip = findChip(wrapper, '工具')
    expect(toolChip.attributes('aria-pressed')).toBe('true')

    const llmChip = findChip(wrapper, '模型')
    expect(llmChip.attributes('aria-pressed')).toBe('false')
    expect(llmChip.find('.filter-chip__check').exists()).toBe(false)

    const errorChip = findChip(wrapper, '失败')
    expect(errorChip.attributes('aria-pressed')).toBe('true')

    const successChip = findChip(wrapper, '已完成')
    expect(successChip.attributes('aria-pressed')).toBe('false')
  })

  it('点击未选中的类型 chip 追加枚举值并发出新数组', async () => {
    const typeFilters = ['user']
    const wrapper = mount(FilterBar, {
      props: { typeFilters },
    })

    await findChip(wrapper, '工具').trigger('click')

    expect(wrapper.emitted('update:typeFilters')).toEqual([[['user', 'tool']]])
    // 不修改原数组
    expect(typeFilters).toEqual(['user'])
  })

  it('点击已选中的类型 chip 移除该枚举值并发出新数组', async () => {
    const wrapper = mount(FilterBar, {
      props: { typeFilters: ['user', 'llm', 'tool'] },
    })

    await findChip(wrapper, '模型').trigger('click')

    expect(wrapper.emitted('update:typeFilters')).toEqual([[['user', 'tool']]])
  })

  it('状态 chips 点击切换并发出 update:statusFilters 新数组', async () => {
    const wrapper = mount(FilterBar, {
      props: { statusFilters: ['success', 'cancelled'] },
    })

    await findChip(wrapper, '进行中').trigger('click')
    expect(wrapper.emitted('update:statusFilters')).toEqual([[['success', 'cancelled', 'running']]])

    await findChip(wrapper, '已取消').trigger('click')
    expect(wrapper.emitted('update:statusFilters')).toEqual([
      [['success', 'cancelled', 'running']],
      [['success']],
    ])
  })

  it('计数区显示「匹配 N / 共 M 条」并设置 aria-live="polite"', () => {
    const wrapper = mount(FilterBar, {
      props: { matchedCount: 2, totalCount: 10 },
    })

    const count = wrapper.find('.filter-bar__count')
    expect(count.text()).toBe('匹配 2 / 共 10 条')
    expect(count.attributes('aria-live')).toBe('polite')
  })

  it('isFiltered 为 false 时清除按钮禁用；为 true 时点击发出 clear', async () => {
    const wrapper = mount(FilterBar, {
      props: { isFiltered: false },
    })

    const button = wrapper.find('.filter-bar__clear')
    expect(button.text()).toBe('清除筛选')
    expect(button.attributes('disabled')).toBeDefined()
    await button.trigger('click')
    expect(wrapper.emitted('clear')).toBeUndefined()

    await wrapper.setProps({ isFiltered: true })
    expect(wrapper.find('.filter-bar__clear').attributes('disabled')).toBeUndefined()
    await wrapper.find('.filter-bar__clear').trigger('click')
    expect(wrapper.emitted('clear')).toEqual([[]])
  })
})
