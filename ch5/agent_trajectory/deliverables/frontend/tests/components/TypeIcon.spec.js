import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import TypeIcon from '@/components/common/TypeIcon.vue'

const TYPES = ['user', 'llm', 'tool', 'system']

describe('TypeIcon', () => {
  it.each(TYPES)('类型 %s 渲染对应类名的内联 SVG', (type) => {
    const wrapper = mount(TypeIcon, { props: { type } })
    const svg = wrapper.find('svg.type-icon')

    expect(svg.exists()).toBe(true)
    expect(svg.classes()).toContain(`type-icon--${type}`)
    expect(svg.attributes('aria-hidden')).toBe('true')
    expect(svg.attributes('viewBox')).toBe('0 0 24 24')
  })

  it('默认尺寸为 16，可通过 size 调整宽高', () => {
    const wrapper = mount(TypeIcon, { props: { type: 'user' } })
    expect(wrapper.find('svg').attributes('width')).toBe('16')
    expect(wrapper.find('svg').attributes('height')).toBe('16')

    const large = mount(TypeIcon, { props: { type: 'tool', size: 24 } })
    expect(large.find('svg').attributes('width')).toBe('24')
    expect(large.find('svg').attributes('height')).toBe('24')
  })

  it('四种类型渲染不同形状（内部结构互不相同）', () => {
    const innerHtmls = TYPES.map((type) => mount(TypeIcon, { props: { type } }).find('svg').element.innerHTML)
    expect(new Set(innerHtmls).size).toBe(4)

    // user 人形：圆形头部 + 身体路径
    const user = mount(TypeIcon, { props: { type: 'user' } })
    expect(user.findAll('circle').length).toBe(1)
    expect(user.findAll('path').length).toBe(1)

    // llm 星形：单一路径，无圆形
    const llm = mount(TypeIcon, { props: { type: 'llm' } })
    expect(llm.findAll('path').length).toBe(1)
    expect(llm.findAll('circle').length).toBe(0)

    // tool 扳手：单一路径，无圆形
    const tool = mount(TypeIcon, { props: { type: 'tool' } })
    expect(tool.findAll('path').length).toBe(1)
    expect(tool.findAll('circle').length).toBe(0)

    // system 齿轮：圆形 + 描边路径
    const system = mount(TypeIcon, { props: { type: 'system' } })
    expect(system.findAll('circle').length).toBe(1)
    expect(system.findAll('path').length).toBe(1)
  })

  it('未知类型安全回退为 system，不抛异常', () => {
    const wrapper = mount(TypeIcon, { props: { type: 'unknown-type' } })
    const svg = wrapper.find('svg')

    expect(svg.exists()).toBe(true)
    expect(svg.classes()).toContain('type-icon--system')
    expect(svg.findAll('circle').length).toBe(1)
  })
})
