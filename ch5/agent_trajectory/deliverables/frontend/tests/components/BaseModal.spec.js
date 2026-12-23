import { afterEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import { mount } from '@vue/test-utils'
import BaseModal from '@/components/common/BaseModal.vue'

let wrapper = null

function mountModal(props = {}, slots = {}) {
  wrapper = mount(BaseModal, {
    props,
    slots,
    attachTo: document.body,
  })
  return wrapper
}

afterEach(() => {
  if (wrapper) {
    wrapper.unmount()
    wrapper = null
  }
  document.body.innerHTML = ''
  document.body.style.overflow = ''
})

describe('BaseModal', () => {
  it('open=false 时不渲染遮罩与对话框', () => {
    mountModal({ open: false, title: '隐藏弹窗' })

    expect(document.querySelector('.base-modal__overlay')).toBeNull()
    expect(document.querySelector('[role="dialog"]')).toBeNull()
    expect(document.body.style.overflow).toBe('')
  })

  it('open=true 时渲染 dialog、标题、默认插槽与 footer 插槽', async () => {
    mountModal(
      { open: true, title: '导入轨迹' },
      {
        default: '<p class="modal-content">确认导入该文件？</p>',
        footer: '<button type="button" class="modal-confirm">确认</button>',
      }
    )
    await nextTick()

    const dialog = document.querySelector('[role="dialog"]')
    expect(dialog).not.toBeNull()
    expect(dialog.classList.contains('base-modal')).toBe(true)
    expect(dialog.getAttribute('aria-modal')).toBe('true')

    const titleEl = dialog.querySelector('.base-modal__title')
    expect(titleEl.textContent.trim()).toBe('导入轨迹')
    expect(titleEl.id).toBeTruthy()
    expect(dialog.getAttribute('aria-labelledby')).toBe(titleEl.id)

    expect(dialog.querySelector('.base-modal__body .modal-content').textContent).toBe('确认导入该文件？')
    expect(dialog.querySelector('.base-modal__footer .modal-confirm').textContent).toBe('确认')
    expect(dialog.querySelector('.base-modal__close').getAttribute('aria-label')).toBe('关闭弹窗')
  })

  it('未提供 footer 插槽时不渲染 footer 区域', async () => {
    mountModal({ open: true, title: '提示' }, { default: '<p>内容</p>' })
    await nextTick()

    expect(document.querySelector('.base-modal__footer')).toBeNull()
  })

  it('closable 时点击关闭按钮、点击遮罩、按 ESC 均发出 close', async () => {
    mountModal({ open: true, title: '可关闭' }, { default: '<p>内容</p>' })
    await nextTick()

    document.querySelector('.base-modal__close').click()
    await nextTick()
    expect(wrapper.emitted('close')).toHaveLength(1)

    const overlay = document.querySelector('.base-modal__overlay')
    overlay.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await nextTick()
    expect(wrapper.emitted('close')).toHaveLength(2)

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await nextTick()
    expect(wrapper.emitted('close')).toHaveLength(3)
  })

  it('点击对话框内部不发出 close', async () => {
    mountModal({ open: true, title: '可关闭' }, { default: '<p class="inner">内容</p>' })
    await nextTick()

    document.querySelector('.inner').dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await nextTick()

    expect(wrapper.emitted('close')).toBeUndefined()
  })

  it('closable=false 时隐藏关闭按钮，点击遮罩与 ESC 均不发出 close', async () => {
    mountModal({ open: true, title: '不可关闭', closable: false }, { default: '<p>内容</p>' })
    await nextTick()

    expect(document.querySelector('.base-modal__close')).toBeNull()

    const overlay = document.querySelector('.base-modal__overlay')
    overlay.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await nextTick()

    expect(wrapper.emitted('close')).toBeUndefined()
  })

  it('打开时聚焦弹窗内首个可聚焦元素并锁定滚动，关闭后恢复焦点与滚动', async () => {
    const trigger = document.createElement('button')
    trigger.textContent = '打开弹窗'
    document.body.appendChild(trigger)
    trigger.focus()
    expect(document.activeElement).toBe(trigger)
    document.body.style.overflow = 'auto'

    mountModal({ open: true, title: '焦点测试' }, { default: '<button type="button" class="inner-btn">操作</button>' })
    await nextTick()

    const closeBtn = document.querySelector('.base-modal__close')
    expect(document.activeElement).toBe(closeBtn)
    expect(document.body.style.overflow).toBe('hidden')

    await wrapper.setProps({ open: false })
    await nextTick()

    expect(document.querySelector('[role="dialog"]')).toBeNull()
    expect(document.activeElement).toBe(trigger)
    expect(document.body.style.overflow).toBe('auto')
  })

  it('无可聚焦元素时聚焦对话框本身（tabindex=-1）', async () => {
    mountModal({ open: true, title: '无按钮', closable: false })
    await nextTick()

    const dialog = document.querySelector('[role="dialog"]')
    expect(dialog.getAttribute('tabindex')).toBe('-1')
    expect(document.activeElement).toBe(dialog)
  })

  it('Tab 焦点在弹窗内可聚焦元素间循环', async () => {
    mountModal(
      { open: true, title: '焦点陷阱' },
      { footer: '<button type="button" class="last-btn">确定</button>' }
    )
    await nextTick()

    const closeBtn = document.querySelector('.base-modal__close')
    const lastBtn = document.querySelector('.last-btn')
    expect(document.activeElement).toBe(closeBtn)

    // Shift+Tab 在首个元素上 → 跳到最后一个
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', shiftKey: true, bubbles: true }))
    expect(document.activeElement).toBe(lastBtn)

    // Tab 在最后一个元素上 → 回到第一个
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', bubbles: true }))
    expect(document.activeElement).toBe(closeBtn)
  })

  it('卸载时清理监听、恢复滚动与焦点', async () => {
    const trigger = document.createElement('button')
    document.body.appendChild(trigger)
    trigger.focus()

    mountModal({ open: true, title: '卸载清理' })
    await nextTick()
    expect(document.body.style.overflow).toBe('hidden')

    wrapper.unmount()
    wrapper = null

    expect(document.body.style.overflow).toBe('')
    expect(document.activeElement).toBe(trigger)
    // 卸载后 ESC 不再触发任何异常
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
  })
})
