import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@/api/http.js', () => ({
  request: vi.fn(),
}))

import { request } from '@/api/http.js'
import { convertSessionLog, deleteSession, fetchDataset, importDataset } from '@/api/trajectoryApi.js'

describe('trajectoryApi', () => {
  beforeEach(() => {
    vi.resetAllMocks()
  })

  it('fetchDataset 以 GET /dataset 请求并返回响应', async () => {
    const dataset = { schemaVersion: '1.0', workspaces: [], sessions: [] }
    request.mockResolvedValue(dataset)

    await expect(fetchDataset()).resolves.toBe(dataset)
    expect(request).toHaveBeenCalledTimes(1)
    expect(request).toHaveBeenCalledWith('/dataset', { method: 'GET', timeoutMs: 15000 })
  })

  it('importDataset 以 POST /sessions/import 提交数据集且超时 30000ms', async () => {
    const dataset = {
      schemaVersion: '1.0',
      workspaces: [{ id: 'ws-1', name: '工作区' }],
      sessions: [],
    }
    const response = {
      importId: 'imp-1',
      importedCount: 1,
      importedSessionIds: ['sess-1'],
      importedWorkspaceIds: ['ws-1'],
    }
    request.mockResolvedValue(response)

    await expect(importDataset(dataset)).resolves.toBe(response)
    expect(request).toHaveBeenCalledTimes(1)
    expect(request).toHaveBeenCalledWith('/sessions/import', {
      method: 'POST',
      body: dataset,
      timeoutMs: 30000,
    })
  })

  it('convertSessionLog 以 POST /sessions/convert 上传原始文件并编码文件名', async () => {
    const response = {
      importId: 'imp-1',
      importedCount: 1,
      importedSessionIds: ['s-1'],
      importedWorkspaceIds: ['ws-dsh'],
      dataset: { schemaVersion: '1.0' },
    }
    request.mockResolvedValue(response)
    const file = { name: 'dsh-session-session-1.zip', size: 2048 }

    await expect(convertSessionLog(file)).resolves.toBe(response)
    expect(request).toHaveBeenCalledTimes(1)
    expect(request).toHaveBeenCalledWith('/sessions/convert?filename=dsh-session-session-1.zip', {
      method: 'POST',
      body: file,
      timeoutMs: 120000,
    })
  })

  it('convertSessionLog 对含特殊字符的文件名执行 encodeURIComponent', async () => {
    request.mockResolvedValue({})
    const file = { name: '日志 v4.jsonl.zstd', size: 1 }

    await convertSessionLog(file)

    expect(request).toHaveBeenCalledWith(
      `/sessions/convert?filename=${encodeURIComponent('日志 v4.jsonl.zstd')}`,
      { method: 'POST', body: file, timeoutMs: 120000 },
    )
  })

  it('deleteSession 以 DELETE /sessions/{id} 请求', async () => {
    const response = { deleted: true, sessionId: 'sess-1' }
    request.mockResolvedValue(response)

    await expect(deleteSession('sess-1')).resolves.toBe(response)
    expect(request).toHaveBeenCalledTimes(1)
    expect(request).toHaveBeenCalledWith('/sessions/sess-1', { method: 'DELETE' })
  })

  it('deleteSession 对含特殊字符的会话 id 执行 encodeURIComponent', async () => {
    request.mockResolvedValue({ deleted: true, sessionId: 'sess/1 a&b=c?d' })

    await deleteSession('sess/1 a&b=c?d')

    expect(request).toHaveBeenCalledWith('/sessions/sess%2F1%20a%26b%3Dc%3Fd', {
      method: 'DELETE',
    })
  })

  it('接口失败时透传 http.js 归一化错误', async () => {
    const error = { status: 404, code: 'SESSION_NOT_FOUND', message: '会话不存在', details: [] }
    request.mockRejectedValue(error)

    await expect(deleteSession('missing')).rejects.toEqual(error)
  })
})
