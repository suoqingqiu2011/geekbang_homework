import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import JsonViewer from '@/components/common/JsonViewer.vue'

describe('JsonViewer', () => {
  it('对象按 2 空格缩进格式化输出到 pre > code 文本节点', () => {
    const value = { name: 'demo', nested: { list: [1, 2, 3] }, ok: true }
    const wrapper = mount(JsonViewer, { props: { value } })
    const pre = wrapper.find('pre.json-viewer__pre')

    expect(pre.exists()).toBe(true)
    expect(pre.attributes('tabindex')).toBe('0')
    const code = pre.find('code')
    expect(code.exists()).toBe(true)
    expect(code.element.textContent).toBe(JSON.stringify(value, null, 2))
    expect(code.text()).toContain('\n  "name": "demo"')
  })

  it('值无法 stringify 时降级为 String(value)', () => {
    const circular = { name: 'loop' }
    circular.self = circular
    const wrapper = mount(JsonViewer, { props: { value: circular } })
    expect(wrapper.find('code').text()).toBe('[object Object]')

    const big = mount(JsonViewer, { props: { value: 10n } })
    expect(big.find('code').text()).toBe('10')
  })

  it('空值 / undefined 安全处理不抛异常', () => {
    const empty = mount(JsonViewer)
    expect(empty.find('pre').exists()).toBe(true)
    expect(empty.find('code').text()).toBe('')

    const nul = mount(JsonViewer, { props: { value: null } })
    expect(nul.find('code').text()).toBe('')
  })

  it('提供 label 时渲染可见小标题并作为 aria-label', () => {
    const wrapper = mount(JsonViewer, { props: { value: { a: 1 }, label: '原始内容' } })
    expect(wrapper.find('.json-viewer__label').text()).toBe('原始内容')
    expect(wrapper.find('pre').attributes('aria-label')).toBe('原始内容')

    const noLabel = mount(JsonViewer, { props: { value: { a: 1 } } })
    expect(noLabel.find('.json-viewer__label').exists()).toBe(false)
    expect(noLabel.find('pre').attributes('aria-label')).toBeUndefined()
  })

  it('含 <script> 等字符时作为纯文本显示，不产生 script/img 元素', () => {
    const value = { html: '<script>alert(1)</script>', img: '<img src=x onerror=alert(1)>' }
    const wrapper = mount(JsonViewer, { props: { value } })

    expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.find('code').element.querySelector('script')).toBeNull()
    expect(wrapper.find('code').element.querySelector('img')).toBeNull()
    expect(wrapper.find('code').text()).toContain('<script>alert(1)</script>')
    expect(wrapper.find('code').text()).toContain('<img src=x onerror=alert(1)>')
  })
})
