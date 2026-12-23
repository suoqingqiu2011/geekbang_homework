import { afterEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import ImportDialog from '@/components/sidebar/ImportDialog.vue'

let wrapper = null

function makeValidDataset() {
  return {
    schemaVersion: '1.0',
    generatedAt: '2026-01-01T00:00:00.000Z',
    workspaces: [{ id: 'ws-1', name: '工作区一' }],
    sessions: [
      {
        id: 's-1',
        workspaceId: 'ws-1',
        title: '导入会话',
        agent: 'demo-agent',
        model: 'demo-model',
        status: 'success',
        startTime: '2026-01-01T00:00:00.000Z',
        endTime: '2026-01-01T00:00:01.000Z',
        calls: [],
      },
    ],
  }
}

// 构造带确定性 text() 的文件对象（避免依赖 jsdom 的 Blob.text 实现）
function createFile(content, name = 'dataset.json', size = null) {
  const file = new File([content], name, { type: 'application/json' })
  Object.defineProperty(file, 'text', {
    value: () => Promise.resolve(content),
    configurable: true,
  })
  if (typeof size === 'number') {
    Object.defineProperty(file, 'size', {
      value: size,
      configurable: true,
    })
  }
  return file
}

async function mountDialog(props = {}) {
  wrapper = mount(ImportDialog, {
    props: {
      open: true,
      importing: false,
      error: null,
      result: null,
      ...props,
    },
    attachTo: document.body,
  })
  await nextTick()
  return wrapper
}

async function selectFile(file) {
  const input = document.querySelector('input[type="file"]')
  Object.defineProperty(input, 'files', {
    value: [file],
    configurable: true,
  })
  input.dispatchEvent(new Event('change'))
  await nextTick()
}

async function clickSubmit() {
  document.querySelector('.import-dialog__submit').click()
  await flushPromises()
  await nextTick()
}

function fireDrag(el, type, files = null) {
  const event = new Event(type, { bubbles: true, cancelable: true })
  if (files) {
    Object.defineProperty(event, 'dataTransfer', {
      value: { files },
      configurable: true,
    })
  }
  el.dispatchEvent(event)
  return event
}

function queryAlert() {
  return document.querySelector('.import-dialog__errors[role="alert"]')
}

afterEach(() => {
  if (wrapper) {
    wrapper.unmount()
    wrapper = null
  }
  document.body.innerHTML = ''
  document.body.style.overflow = ''
})

describe('ImportDialog', () => {
  it('open=true 时渲染弹窗标题、拖拽区、格式说明与初始禁用按钮', async () => {
    await mountDialog()

    const dialog = document.querySelector('[role="dialog"]')
    expect(dialog).not.toBeNull()
    expect(dialog.querySelector('.base-modal__title').textContent.trim()).toBe('导入轨迹')

    const dropzone = document.querySelector('.import-dialog__dropzone')
    expect(dropzone).not.toBeNull()
    expect(dropzone.getAttribute('role')).toBe('button')
    expect(dropzone.getAttribute('tabindex')).toBe('0')
    expect(dropzone.textContent).toContain('拖拽')
    expect(dropzone.textContent).toContain('.json')
    expect(dropzone.textContent).toContain('点击选择文件')

    const input = document.querySelector('input[type="file"]')
    expect(input.getAttribute('accept')).toBe('.json,.zip,.jsonl,.jsonl.zstd,application/json')

    expect(document.body.textContent).toContain('schemaVersion')
    expect(document.body.textContent).toContain('workspaces')
    expect(document.body.textContent).toContain('sessions')
    expect(document.body.textContent).toContain('5MB')
    expect(document.body.textContent).toContain('docs/trajectory-schema.md')

    const submit = document.querySelector('.import-dialog__submit')
    expect(submit.disabled).toBe(true)
    expect(submit.textContent.trim()).toBe('导入')
    expect(document.querySelector('.import-dialog__cancel').disabled).toBe(false)
  })

  it('点击拖拽区与键盘 Enter/Space 触发文件选择', async () => {
    await mountDialog()
    const input = document.querySelector('input[type="file"]')
    const clickSpy = vi.spyOn(input, 'click').mockImplementation(() => {})
    const dropzone = document.querySelector('.import-dialog__dropzone')

    dropzone.click()
    dropzone.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
    dropzone.dispatchEvent(new KeyboardEvent('keydown', { key: ' ', bubbles: true }))

    expect(clickSpy).toHaveBeenCalledTimes(3)
    clickSpy.mockRestore()
  })

  it('选择文件后显示文件名与大小 KB', async () => {
    await mountDialog()
    await selectFile(createFile('{}', 'my-trace.json', 2048))

    const info = document.querySelector('.import-dialog__file-info')
    expect(info).not.toBeNull()
    expect(info.textContent).toContain('my-trace.json')
    expect(info.textContent).toContain('2.0 KB')
    expect(document.querySelector('.import-dialog__submit').disabled).toBe(false)
  })

  it('非 .json 文件被拒绝并提示，不发出 import', async () => {
    await mountDialog()
    await selectFile(createFile('{}', 'notes.txt'))
    await clickSubmit()

    expect(wrapper.emitted('import')).toBeUndefined()
    const alert = queryAlert()
    expect(alert).not.toBeNull()
    expect(alert.textContent).toContain('仅支持 .json、.zip、.jsonl 或 .jsonl.zstd 文件')
  })

  it('扩展名不区分大小写（.JSON 允许）', async () => {
    await mountDialog()
    const dataset = makeValidDataset()
    await selectFile(createFile(JSON.stringify(dataset), 'DATASET.JSON'))
    await clickSubmit()

    expect(wrapper.emitted('import')).toHaveLength(1)
  })

  it('超过 5MB 的文件被拒绝并提示当前大小，不发出 import', async () => {
    await mountDialog()
    await selectFile(createFile('{}', 'big.json', 6 * 1024 * 1024))
    await clickSubmit()

    expect(wrapper.emitted('import')).toBeUndefined()
    const alert = queryAlert()
    expect(alert).not.toBeNull()
    expect(alert.textContent).toContain('文件大小超过 5MB 限制（当前 6.0 MB）')
  })

  it('恰好 5MB 的文件不因大小被拒绝', async () => {
    await mountDialog()
    const dataset = makeValidDataset()
    await selectFile(createFile(JSON.stringify(dataset), 'limit.json', 5 * 1024 * 1024))
    await clickSubmit()

    expect(wrapper.emitted('import')).toHaveLength(1)
  })

  it('非法 JSON 提示解析失败，不发出 import', async () => {
    await mountDialog()
    await selectFile(createFile('{ "schemaVersion": ', 'broken.json'))
    await clickSubmit()

    expect(wrapper.emitted('import')).toBeUndefined()
    const alert = queryAlert()
    expect(alert).not.toBeNull()
    expect(alert.textContent).toContain('JSON 解析失败：')
  })

  it('validateTrajectory 失败时最多展示前 10 条错误并提示剩余数量，不发出 import', async () => {
    await mountDialog()
    const invalidDataset = {
      schemaVersion: '0.9',
      generatedAt: 'not-a-time',
      workspaces: [],
      sessions: Array.from({ length: 12 }, () => ({})),
    }
    await selectFile(createFile(JSON.stringify(invalidDataset), 'invalid.json'))
    await clickSubmit()

    expect(wrapper.emitted('import')).toBeUndefined()
    const alert = queryAlert()
    expect(alert).not.toBeNull()
    const items = alert.querySelectorAll('.import-dialog__error-item')
    expect(items).toHaveLength(10)
    expect(items[0].textContent).toContain('schemaVersion:')
    expect(alert.textContent).toMatch(/另有 \d+ 条错误未显示/)
  })

  it('合法文件通过预检后发出 import(parsed)', async () => {
    await mountDialog()
    const dataset = makeValidDataset()
    await selectFile(createFile(JSON.stringify(dataset), 'dataset.json'))
    await clickSubmit()

    const emitted = wrapper.emitted('import')
    expect(emitted).toHaveLength(1)
    expect(emitted[0][0]).toEqual(dataset)
    expect(queryAlert()).toBeNull()
  })

  it('选择新文件时清空旧错误', async () => {
    await mountDialog()
    await selectFile(createFile('{}', 'notes.txt'))
    await clickSubmit()
    expect(queryAlert()).not.toBeNull()

    await selectFile(createFile('{}', 'dataset.json'))
    expect(queryAlert()).toBeNull()
  })

  it('点击取消按钮发出 close', async () => {
    await mountDialog()

    document.querySelector('.import-dialog__cancel').click()
    await nextTick()

    expect(wrapper.emitted('close')).toHaveLength(1)
  })

  it('点击弹窗关闭按钮与按 ESC 发出 close', async () => {
    await mountDialog()

    document.querySelector('.base-modal__close').click()
    await nextTick()
    expect(wrapper.emitted('close')).toHaveLength(1)

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await nextTick()
    expect(wrapper.emitted('close')).toHaveLength(2)
  })

  it('importing 为 true 时禁用按钮、不显示关闭按钮且不响应关闭', async () => {
    await mountDialog({ importing: true })

    expect(document.querySelector('.base-modal__close')).toBeNull()

    const cancel = document.querySelector('.import-dialog__cancel')
    const submit = document.querySelector('.import-dialog__submit')
    expect(cancel.disabled).toBe(true)
    expect(submit.disabled).toBe(true)
    expect(submit.textContent.trim()).toBe('导入中…')
    expect(submit.getAttribute('aria-busy')).toBe('true')
    expect(document.querySelector('input[type="file"]').disabled).toBe(true)

    // 遮罩点击、ESC、取消按钮均不发出 close
    document.querySelector('.base-modal__overlay').dispatchEvent(new MouseEvent('click', { bubbles: true }))
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    cancel.click()
    await nextTick()
    expect(wrapper.emitted('close')).toBeUndefined()
  })

  it('importing 为 true 时点击拖拽区不打开文件选择', async () => {
    await mountDialog({ importing: true })
    const input = document.querySelector('input[type="file"]')
    const clickSpy = vi.spyOn(input, 'click').mockImplementation(() => {})

    document.querySelector('.import-dialog__dropzone').click()
    await nextTick()

    expect(clickSpy).not.toHaveBeenCalled()
    clickSpy.mockRestore()
  })

  it('展示后端错误 message（含错误码）与最多 10 条 details', async () => {
    await mountDialog({
      error: {
        status: 422,
        code: 'VALIDATION_ERROR',
        message: '数据集校验失败',
        details: Array.from({ length: 12 }, (_, index) => ({
          path: `sessions[${index}].id`,
          message: 'id 必须为非空字符串',
        })),
      },
    })

    const alert = queryAlert()
    expect(alert).not.toBeNull()
    expect(alert.textContent).toContain('[VALIDATION_ERROR] 数据集校验失败')

    const items = alert.querySelectorAll('.import-dialog__error-item')
    expect(items).toHaveLength(10)
    expect(items[0].textContent.trim()).toBe('sessions[0].id: id 必须为非空字符串')
    expect(alert.textContent).toContain('另有 2 条错误未显示')
  })

  it('后端错误无 details 时仅展示 message 行', async () => {
    await mountDialog({
      error: {
        status: 409,
        code: 'DUPLICATE_SESSION_ID',
        message: '会话 ID 冲突',
        details: [],
      },
    })

    const alert = queryAlert()
    expect(alert).not.toBeNull()
    expect(alert.textContent).toContain('[DUPLICATE_SESSION_ID] 会话 ID 冲突')
    expect(alert.querySelectorAll('.import-dialog__error-item')).toHaveLength(0)
    expect(alert.textContent).not.toContain('另有')
  })

  it('拖拽文件：dragenter/dragover 高亮，dragleave 复位，drop 选中第一个文件', async () => {
    await mountDialog()
    const dropzone = document.querySelector('.import-dialog__dropzone')

    fireDrag(dropzone, 'dragenter')
    await nextTick()
    expect(dropzone.classList.contains('import-dialog__dropzone--dragging')).toBe(true)

    fireDrag(dropzone, 'dragover')
    await nextTick()
    expect(dropzone.classList.contains('import-dialog__dropzone--dragging')).toBe(true)

    fireDrag(dropzone, 'dragleave')
    await nextTick()
    expect(dropzone.classList.contains('import-dialog__dropzone--dragging')).toBe(false)

    fireDrag(dropzone, 'dragenter')
    await nextTick()
    const file = createFile('{}', 'dropped.json', 1024)
    fireDrag(dropzone, 'drop', [file])
    await nextTick()

    expect(dropzone.classList.contains('import-dialog__dropzone--dragging')).toBe(false)
    const info = document.querySelector('.import-dialog__file-info')
    expect(info).not.toBeNull()
    expect(info.textContent).toContain('dropped.json')
    expect(document.querySelector('.import-dialog__submit').disabled).toBe(false)
  })

  it('拖拽多个文件时取第一个并提示仅支持单文件', async () => {
    await mountDialog()
    const dropzone = document.querySelector('.import-dialog__dropzone')
    const first = createFile('{}', 'first.json')
    const second = createFile('{}', 'second.json')

    fireDrag(dropzone, 'drop', [first, second])
    await nextTick()

    const info = document.querySelector('.import-dialog__file-info')
    expect(info.textContent).toContain('first.json')
    expect(info.textContent).not.toContain('second.json')
    const alert = queryAlert()
    expect(alert).not.toBeNull()
    expect(alert.textContent).toContain('仅支持单文件')
  })

  it('重新打开弹窗时清空本地状态', async () => {
    await mountDialog()
    await selectFile(createFile('{}', 'notes.txt'))
    await clickSubmit()
    expect(queryAlert()).not.toBeNull()

    await wrapper.setProps({ open: false })
    await nextTick()
    expect(document.querySelector('[role="dialog"]')).toBeNull()

    await wrapper.setProps({ open: true })
    await nextTick()

    expect(document.querySelector('.import-dialog__file-info')).toBeNull()
    expect(queryAlert()).toBeNull()
    expect(document.querySelector('.import-dialog__submit').disabled).toBe(true)
  })

  it('选择 .zip 日志后按钮变为「转换并导入」，点击发出 convert 且不发出 import', async () => {
    await mountDialog()
    const file = createFile('zip-bytes', 'dsh-session-session-1.zip')
    await selectFile(file)

    const submit = document.querySelector('.import-dialog__submit')
    expect(submit.textContent.trim()).toBe('转换并导入')
    await clickSubmit()

    const emitted = wrapper.emitted('convert')
    expect(emitted).toHaveLength(1)
    expect(emitted[0][0]).toBe(file)
    expect(wrapper.emitted('import')).toBeUndefined()
    expect(queryAlert()).toBeNull()
  })

  it('选择 .jsonl 与 .jsonl.zstd 日志直接发出 convert（跳过解压由后端处理）', async () => {
    await mountDialog()
    await selectFile(createFile('log', 'session.v4.jsonl'))
    expect(document.querySelector('.import-dialog__submit').textContent.trim()).toBe('转换并导入')
    await clickSubmit()

    await selectFile(createFile('log', 'session.v4.jsonl.zstd'))
    expect(document.querySelector('.import-dialog__submit').textContent.trim()).toBe('转换并导入')
    await clickSubmit()

    expect(wrapper.emitted('convert')).toHaveLength(2)
    expect(wrapper.emitted('import')).toBeUndefined()
  })

  it('超过 50MB 的日志文件被拒绝并提示当前大小，不发出 convert', async () => {
    await mountDialog()
    await selectFile(createFile('zip', 'big.zip', 51 * 1024 * 1024))
    await clickSubmit()

    expect(wrapper.emitted('convert')).toBeUndefined()
    const alert = queryAlert()
    expect(alert).not.toBeNull()
    expect(alert.textContent).toContain('文件大小超过 50MB 限制（当前 51.0 MB）')
  })

  it('importing 为 true 且已选日志时按钮文案为「转换中…」', async () => {
    await mountDialog()
    await selectFile(createFile('zip', 'logs.zip'))
    await wrapper.setProps({ importing: true })
    await nextTick()

    const submit = document.querySelector('.import-dialog__submit')
    expect(submit.textContent.trim()).toBe('转换中…')
    expect(submit.disabled).toBe(true)
  })

  it('转换成功结果面板：展示会话/调用数，下载 JSON 并可点击完成关闭', async () => {
    const dataset = {
      schemaVersion: '1.0',
      generatedAt: '2026-01-01T00:00:00.000Z',
      workspaces: [{ id: 'ws-dsh', name: 'agent_trajectory' }],
      sessions: [
        { id: 'session-demo-1', workspaceId: 'ws-dsh', calls: [{ id: 'c1' }, { id: 'c2' }] },
        { id: 'session-demo-2', workspaceId: 'ws-dsh', calls: [{ id: 'c3' }] },
      ],
    }
    await mountDialog({
      result: {
        importId: 'imp-1',
        importedCount: 2,
        importedSessionIds: ['session-demo-1', 'session-demo-2'],
        importedWorkspaceIds: ['ws-dsh'],
        dataset,
      },
    })

    const panel = document.querySelector('.import-dialog__result')
    expect(panel).not.toBeNull()
    expect(panel.textContent).toContain('转换完成')
    expect(panel.textContent).toContain('会话数：2')
    expect(panel.textContent).toContain('调用数：3')
    expect(document.querySelector('.import-dialog__dropzone')).toBeNull()
    expect(document.querySelector('.import-dialog__submit')).toBeNull()

    const originalCreate = URL.createObjectURL
    const originalRevoke = URL.revokeObjectURL
    URL.createObjectURL = vi.fn(() => 'blob:mock')
    URL.revokeObjectURL = vi.fn()
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => {})
    document.querySelector('.import-dialog__download').click()
    expect(URL.createObjectURL).toHaveBeenCalledTimes(1)
    expect(clickSpy).toHaveBeenCalledTimes(1)
    const anchor = clickSpy.mock.contexts[0]
    expect(anchor.download).toBe('dsh-dataset-session-demo-1.json')
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:mock')
    clickSpy.mockRestore()
    URL.createObjectURL = originalCreate
    URL.revokeObjectURL = originalRevoke

    document.querySelector('.import-dialog__done').click()
    await nextTick()
    expect(wrapper.emitted('close')).toHaveLength(1)
  })

  it('Pi v3 转换结果：下载文件名为 pi-dataset-<sessionId>.json', async () => {
    const dataset = {
      schemaVersion: '1.0',
      generatedAt: '2026-01-01T00:00:00.000Z',
      workspaces: [{ id: 'ws-pi', name: 'pi-ltm' }],
      sessions: [
        {
          id: '01a1f1ff-e3b6-71d2-8436-9f5ad531c2f3',
          workspaceId: 'ws-pi',
          agent: 'pi',
          calls: [{ id: 'c1' }],
        },
      ],
    }
    await mountDialog({
      result: {
        importId: 'imp-2',
        importedCount: 1,
        importedSessionIds: ['01a1f1ff-e3b6-71d2-8436-9f5ad531c2f3'],
        importedWorkspaceIds: ['ws-pi'],
        dataset,
      },
    })

    const originalCreate = URL.createObjectURL
    const originalRevoke = URL.revokeObjectURL
    URL.createObjectURL = vi.fn(() => 'blob:mock')
    URL.revokeObjectURL = vi.fn()
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => {})
    document.querySelector('.import-dialog__download').click()
    const anchor = clickSpy.mock.contexts[0]
    expect(anchor.download).toBe(
      'pi-dataset-01a1f1ff-e3b6-71d2-8436-9f5ad531c2f3.json'
    )
    clickSpy.mockRestore()
    URL.createObjectURL = originalCreate
    URL.revokeObjectURL = originalRevoke
  })

  it('Qoder 转换结果：下载文件名为 qoder-dataset-<sessionId>.json', async () => {
    const dataset = {
      schemaVersion: '1.0',
      generatedAt: '2026-01-01T00:00:00.000Z',
      workspaces: [{ id: 'ws-qoder-5f7a81ee', name: '8fd1a3b0' }],
      sessions: [
        {
          id: '8fd1a3b0-d6af-4c0a-a4ef-160513e4e47a',
          workspaceId: 'ws-qoder-5f7a81ee',
          agent: 'qoder',
          calls: [{ id: 'c1' }],
        },
      ],
    }
    await mountDialog({
      result: {
        importId: 'imp-3',
        importedCount: 1,
        importedSessionIds: ['8fd1a3b0-d6af-4c0a-a4ef-160513e4e47a'],
        importedWorkspaceIds: ['ws-qoder-5f7a81ee'],
        dataset,
      },
    })

    const originalCreate = URL.createObjectURL
    const originalRevoke = URL.revokeObjectURL
    URL.createObjectURL = vi.fn(() => 'blob:mock')
    URL.revokeObjectURL = vi.fn()
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => {})
    document.querySelector('.import-dialog__download').click()
    const anchor = clickSpy.mock.contexts[0]
    expect(anchor.download).toBe('qoder-dataset-8fd1a3b0-d6af-4c0a-a4ef-160513e4e47a.json')
    clickSpy.mockRestore()
    URL.createObjectURL = originalCreate
    URL.revokeObjectURL = originalRevoke
  })

  it('Codex 转换结果：下载文件名为 codex-dataset-<sessionId>.json', async () => {
    const dataset = {
      schemaVersion: '1.0',
      generatedAt: '2026-01-01T00:00:00.000Z',
      workspaces: [{ id: 'ws-codex-d5c28758', name: 'new-chat-4' }],
      sessions: [
        {
          id: '01a2a186-9e0e-7df0-b646-afb6bf02dc90',
          workspaceId: 'ws-codex-d5c28758',
          agent: 'codex',
          calls: [{ id: 'c1' }],
        },
      ],
    }
    await mountDialog({
      result: {
        importId: 'imp-4',
        importedCount: 1,
        importedSessionIds: ['01a2a186-9e0e-7df0-b646-afb6bf02dc90'],
        importedWorkspaceIds: ['ws-codex-d5c28758'],
        dataset,
      },
    })

    const originalCreate = URL.createObjectURL
    const originalRevoke = URL.revokeObjectURL
    URL.createObjectURL = vi.fn(() => 'blob:mock')
    URL.revokeObjectURL = vi.fn()
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => {})
    document.querySelector('.import-dialog__download').click()
    const anchor = clickSpy.mock.contexts[0]
    expect(anchor.download).toBe(
      'codex-dataset-01a2a186-9e0e-7df0-b646-afb6bf02dc90.json'
    )
    clickSpy.mockRestore()
    URL.createObjectURL = originalCreate
    URL.revokeObjectURL = originalRevoke
  })
})
