import { describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { mount } from '@vue/test-utils'
import App from '@/App.vue'

vi.mock('vue-router', async () => {
  const { defineComponent } = await import('vue')
  const BrokenView = defineComponent({
    name: 'BrokenView',
    setup() {
      throw new Error('boom-render')
    },
  })
  return { RouterView: BrokenView }
})

describe('App', () => {
  it('子组件渲染异常时展示降级面板而不白屏', async () => {
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => {})

    const wrapper = mount(App)
    await nextTick()

    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('页面渲染出现异常')
    expect(wrapper.text()).toContain('boom-render')
    expect(wrapper.find('button').text()).toBe('重新加载')

    warnSpy.mockRestore()
    errorSpy.mockRestore()
  })
})
