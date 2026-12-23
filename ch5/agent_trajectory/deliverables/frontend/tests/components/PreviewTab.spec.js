import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import PreviewTab from '@/components/detail/PreviewTab.vue'

describe('PreviewTab', () => {
  it('preview 为 null 或空字符串时显示「暂无预览」', () => {
    const nul = mount(PreviewTab, { props: { preview: null } })
    expect(nul.text()).toBe('暂无预览')
    expect(nul.find('.preview-text').exists()).toBe(false)
    expect(nul.find('.json-viewer').exists()).toBe(false)

    const empty = mount(PreviewTab, { props: { preview: '' } })
    expect(empty.text()).toBe('暂无预览')
  })

  it('普通文本保留换行与空白并原样展示', () => {
    const text = '第一行\n第二行\n  缩进的第三行'
    const wrapper = mount(PreviewTab, { props: { preview: text } })
    const pre = wrapper.find('pre.preview-text')

    expect(pre.exists()).toBe(true)
    expect(pre.element.textContent).toBe(text)
    expect(wrapper.find('.json-viewer').exists()).toBe(false)
  })

  it('JSON 字符串通过 JsonViewer 格式化展示', () => {
    const preview = '{"name":"demo","list":[1,2,3],"ok":true}'
    const wrapper = mount(PreviewTab, { props: { preview } })

    expect(wrapper.find('.json-viewer').exists()).toBe(true)
    expect(wrapper.find('.preview-text').exists()).toBe(false)
    expect(wrapper.find('pre code').element.textContent).toBe(
      JSON.stringify(JSON.parse(preview), null, 2)
    )
  })

  it('JSON 数组字符串同样格式化展示', () => {
    const preview = '  [1, {"x": true}]  '
    const wrapper = mount(PreviewTab, { props: { preview } })

    expect(wrapper.find('.json-viewer').exists()).toBe(true)
    expect(wrapper.find('pre code').element.textContent).toBe(
      JSON.stringify(JSON.parse(preview), null, 2)
    )
  })

  it('以 { 开头但解析失败的文本回退为普通文本', () => {
    const preview = '{not valid json'
    const wrapper = mount(PreviewTab, { props: { preview } })

    expect(wrapper.find('.json-viewer').exists()).toBe(false)
    expect(wrapper.find('pre.preview-text').element.textContent).toBe(preview)
  })

  it('含 <script> 等字符的纯文本按文本展示，不产生 script/img 元素', () => {
    const preview = '<script>alert(1)</script><img src=x onerror=alert(1)></pre><b>x</b>'
    const wrapper = mount(PreviewTab, { props: { preview } })
    const pre = wrapper.find('pre.preview-text')

    expect(pre.exists()).toBe(true)
    expect(pre.element.textContent).toBe(preview)
    expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.find('b').exists()).toBe(false)
  })

  it('JSON 字符串中的 HTML/脚本字符作为文本展示，不产生 script/img 元素', () => {
    const preview = '{"html":"<script>alert(1)</script>","img":"<img src=x onerror=alert(1)>"}'
    const wrapper = mount(PreviewTab, { props: { preview } })

    expect(wrapper.find('.json-viewer').exists()).toBe(true)
    expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.find('img').exists()).toBe(false)
    const codeText = wrapper.find('pre code').element.textContent
    expect(codeText).toContain('<script>alert(1)</script>')
    expect(codeText).toContain('<img src=x onerror=alert(1)>')
  })
})
