import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import RawTab from '@/components/detail/RawTab.vue'

const originalClipboardDescriptor = Object.getOwnPropertyDescriptor(
  window.navigator,
  'clipboard'
)

function setClipboard(value) {
  Object.defineProperty(window.navigator, 'clipboard', {
    value,
    configurable: true,
    writable: true,
  })
}

async function flushMicrotasks() {
  await Promise.resolve()
  await Promise.resolve()
  await Promise.resolve()
}

beforeEach(() => {
  setClipboard(undefined)
})

afterEach(() => {
  if (originalClipboardDescriptor) {
    Object.defineProperty(window.navigator, 'clipboard', originalClipboardDescriptor)
  } else {
    delete window.navigator.clipboard
  }
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('RawTab', () => {
  it('raw 为空时显示「暂无原始内容」且不渲染复制按钮', () => {
    const nul = mount(RawTab, { props: { raw: null } })
    expect(nul.text()).toBe('暂无原始内容')
    expect(nul.find('.raw-tab__copy').exists()).toBe(false)
    expect(nul.find('pre').exists()).toBe(false)

    const empty = mount(RawTab, { props: { raw: '' } })
    expect(empty.text()).toBe('暂无原始内容')
    expect(empty.find('.raw-tab__copy').exists()).toBe(false)
  })

  it('对象通过 JsonViewer 格式化展示，并提供复制按钮', () => {
    const raw = { id: 'call-1', payload: { list: [1, 2, 3], ok: true } }
    const wrapper = mount(RawTab, { props: { raw } })

    expect(wrapper.find('.json-viewer').exists()).toBe(true)
    expect(wrapper.find('.raw-text').exists()).toBe(false)
    expect(wrapper.find('pre code').element.textContent).toBe(JSON.stringify(raw, null, 2))

    const copyButton = wrapper.find('.raw-tab__copy')
    expect(copyButton.exists()).toBe(true)
    expect(copyButton.attributes('aria-label')).toBe('复制原始内容')
    expect(wrapper.find('.raw-tab__feedback').attributes('aria-live')).toBe('polite')
  })

  it('JSON 字符串解析后交给 JsonViewer 展示', () => {
    const raw = '{"a":1,"b":["x","y"]}'
    const wrapper = mount(RawTab, { props: { raw } })

    expect(wrapper.find('.json-viewer').exists()).toBe(true)
    expect(wrapper.find('.raw-text').exists()).toBe(false)
    expect(wrapper.find('pre code').element.textContent).toBe(
      JSON.stringify(JSON.parse(raw), null, 2)
    )
  })

  it('非 JSON 字符串原样纯文本展示（不额外加引号）', () => {
    const raw = '第一行\n第二行 <b>粗体</b>'
    const wrapper = mount(RawTab, { props: { raw } })
    const pre = wrapper.find('pre.raw-text')

    expect(pre.exists()).toBe(true)
    expect(pre.attributes('tabindex')).toBe('0')
    expect(pre.element.textContent).toBe(raw)
    expect(wrapper.find('.json-viewer').exists()).toBe(false)
    expect(wrapper.find('b').exists()).toBe(false)
  })

  it('复制成功时写入格式化文本并反馈「已复制」，2 秒后清除', async () => {
    vi.useFakeTimers()
    const raw = { a: 1, nested: { b: 2 } }
    const writeText = vi.fn().mockResolvedValue(undefined)
    setClipboard({ writeText })

    const wrapper = mount(RawTab, { props: { raw } })
    await wrapper.find('.raw-tab__copy').trigger('click')
    await flushMicrotasks()

    expect(writeText).toHaveBeenCalledTimes(1)
    expect(writeText).toHaveBeenCalledWith(JSON.stringify(raw, null, 2))
    expect(wrapper.find('.raw-tab__feedback').text()).toBe('已复制')

    vi.advanceTimersByTime(2000)
    await wrapper.vm.$nextTick()
    expect(wrapper.find('.raw-tab__feedback').text()).toBe('')
  })

  it('复制 JSON 字符串时写入格式化后的 JSON 文本', async () => {
    const raw = '{"a":1,"b":2}'
    const writeText = vi.fn().mockResolvedValue(undefined)
    setClipboard({ writeText })

    const wrapper = mount(RawTab, { props: { raw } })
    await wrapper.find('.raw-tab__copy').trigger('click')
    await flushMicrotasks()

    expect(writeText).toHaveBeenCalledWith(JSON.stringify(JSON.parse(raw), null, 2))
    expect(wrapper.find('.raw-tab__feedback').text()).toBe('已复制')
  })

  it('Clipboard API 拒绝时反馈失败并选中 pre 文本', async () => {
    const raw = 'plain text content'
    const writeText = vi.fn().mockRejectedValue(new Error('denied'))
    setClipboard({ writeText })
    const selection = { removeAllRanges: vi.fn(), addRange: vi.fn() }
    vi.spyOn(window, 'getSelection').mockReturnValue(selection)

    const wrapper = mount(RawTab, { props: { raw } })
    await wrapper.find('.raw-tab__copy').trigger('click')
    await flushMicrotasks()

    expect(wrapper.find('.raw-tab__feedback').text()).toBe('复制失败，请手动选择文本复制')
    expect(selection.removeAllRanges).toHaveBeenCalled()
    expect(selection.addRange).toHaveBeenCalledTimes(1)
    const range = selection.addRange.mock.calls[0][0]
    expect(range.toString()).toContain(raw)
  })

  it('Clipboard API 不可用时反馈失败提示', async () => {
    setClipboard(undefined)
    const wrapper = mount(RawTab, { props: { raw: 'fallback text' } })

    await wrapper.find('.raw-tab__copy').trigger('click')
    await flushMicrotasks()

    expect(wrapper.find('.raw-tab__feedback').text()).toBe('复制失败，请手动选择文本复制')
  })

  it('卸载时清理反馈定时器', async () => {
    vi.useFakeTimers()
    const writeText = vi.fn().mockResolvedValue(undefined)
    setClipboard({ writeText })

    const wrapper = mount(RawTab, { props: { raw: { a: 1 } } })
    await wrapper.find('.raw-tab__copy').trigger('click')
    await flushMicrotasks()
    expect(vi.getTimerCount()).toBe(1)

    wrapper.unmount()
    expect(vi.getTimerCount()).toBe(0)
  })

  it('含 HTML/脚本字符时作为纯文本显示，不产生 script/img 元素', () => {
    const raw = { html: '<script>alert(1)</script>', img: '<img src=x onerror=alert(1)>' }
    const wrapper = mount(RawTab, { props: { raw } })

    expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.find('img').exists()).toBe(false)
    const text = wrapper.find('pre code').element.textContent
    expect(text).toContain('<script>alert(1)</script>')
    expect(text).toContain('<img src=x onerror=alert(1)>')
  })
})
