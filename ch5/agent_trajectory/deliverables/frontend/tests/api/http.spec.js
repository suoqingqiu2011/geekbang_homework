import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { request } from '../../src/api/http.js'

/**
 * 构造 fetch 响应桩对象。
 * @param {{ ok?: boolean, status?: number, body?: string }} [options]
 * @returns {Object}
 */
function makeResponse({ ok = true, status = 200, body = '' } = {}) {
  return { ok, status, text: vi.fn().mockResolvedValue(body) }
}

describe('request', () => {
  let fetchMock

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('成功响应解析 JSON 并返回数据', async () => {
    fetchMock.mockResolvedValue(makeResponse({ body: JSON.stringify({ schemaVersion: '1.0' }) }))

    const data = await request('/dataset')

    expect(data).toEqual({ schemaVersion: '1.0' })
    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/dataset')
    expect(init.method).toBe('GET')
    expect(init.headers).toEqual({ Accept: 'application/json' })
    expect(init.body).toBeUndefined()
    expect(init.signal.aborted).toBe(false)
  })

  it('空响应体返回 null', async () => {
    fetchMock.mockResolvedValueOnce(makeResponse({ body: '' }))
    await expect(request('/sessions/sess-1', { method: 'DELETE' })).resolves.toBeNull()

    fetchMock.mockResolvedValueOnce(makeResponse({ body: '   \n' }))
    await expect(request('/dataset')).resolves.toBeNull()
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('非 2xx 且响应体含 error 对象时按 error 归一化并规范化 details', async () => {
    const body = JSON.stringify({
      error: {
        code: 'VALIDATION_ERROR',
        message: '请求数据校验失败',
        details: [
          { path: 'sessions[0].id', message: 'id 不能为空' },
          { path: 123, message: null },
          'invalid',
        ],
      },
    })
    fetchMock.mockResolvedValue(makeResponse({ ok: false, status: 422, body }))

    await expect(request('/sessions/import', { method: 'POST', body: {} })).rejects.toEqual({
      status: 422,
      code: 'VALIDATION_ERROR',
      message: '请求数据校验失败',
      details: [
        { path: 'sessions[0].id', message: 'id 不能为空' },
        { path: '', message: '' },
        { path: '', message: '' },
      ],
    })
  })

  it('error 对象缺省 code/message 时按状态码映射兜底且 details 非数组归一化为空数组', async () => {
    const body = JSON.stringify({ error: { details: 'oops' } })
    fetchMock.mockResolvedValue(makeResponse({ ok: false, status: 409, body }))

    await expect(request('/sessions/import', { method: 'POST', body: {} })).rejects.toEqual({
      status: 409,
      code: 'DUPLICATE_SESSION_ID',
      message: '请求失败（HTTP 409）',
      details: [],
    })
  })

  it('非 2xx 且响应体非 JSON 时按状态码映射错误码', async () => {
    const cases = [
      [400, 'INVALID_JSON'],
      [403, 'READONLY_SESSION'],
      [404, 'NOT_FOUND'],
      [409, 'DUPLICATE_SESSION_ID'],
      [413, 'PAYLOAD_TOO_LARGE'],
      [422, 'VALIDATION_ERROR'],
      [500, 'INTERNAL_ERROR'],
      [418, 'HTTP_ERROR'],
    ]
    for (const [status, code] of cases) {
      fetchMock.mockResolvedValueOnce(
        makeResponse({ ok: false, status, body: '<html>bad gateway</html>' }),
      )
      await expect(request('/dataset')).rejects.toEqual({
        status,
        code,
        message: `请求失败（HTTP ${status}）`,
        details: [],
      })
    }
    expect(fetchMock).toHaveBeenCalledTimes(cases.length)
  })

  it('非 2xx 且响应体为 JSON 但不含 error 对象时仍按状态码映射', async () => {
    fetchMock.mockResolvedValue(
      makeResponse({ ok: false, status: 404, body: JSON.stringify({ detail: 'Not Found' }) }),
    )

    await expect(request('/dataset')).rejects.toEqual({
      status: 404,
      code: 'NOT_FOUND',
      message: '请求失败（HTTP 404）',
      details: [],
    })
  })

  it('2xx 但响应体非合法 JSON 时返回 INVALID_RESPONSE', async () => {
    fetchMock.mockResolvedValue(makeResponse({ ok: true, status: 200, body: 'not-json' }))

    await expect(request('/dataset')).rejects.toEqual({
      status: 200,
      code: 'INVALID_RESPONSE',
      message: '服务端返回了无法解析的数据',
      details: [],
    })
  })

  it('网络失败归一化为 NETWORK_ERROR', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))

    await expect(request('/dataset')).rejects.toEqual({
      status: 0,
      code: 'NETWORK_ERROR',
      message: '无法连接后端服务，请确认服务已在 127.0.0.1:8000 启动',
      details: [],
    })
  })

  it('请求超时（AbortError）归一化为 TIMEOUT', async () => {
    fetchMock.mockImplementation(
      (url, init) =>
        new Promise((resolve, reject) => {
          init.signal.addEventListener('abort', () => {
            const error = new Error('The operation was aborted')
            error.name = 'AbortError'
            reject(error)
          })
        }),
    )

    await expect(request('/dataset', { timeoutMs: 10 })).rejects.toEqual({
      status: 0,
      code: 'TIMEOUT',
      message: '请求超时，请稍后重试',
      details: [],
    })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('POST 请求将 body 序列化为 JSON 并设置 Content-Type', async () => {
    const payload = { workspaces: [{ id: 'ws-1', name: '工作区' }], sessions: [] }
    fetchMock.mockResolvedValue(
      makeResponse({ ok: true, status: 201, body: JSON.stringify({ importId: 'imp-1' }) }),
    )

    const data = await request('/sessions/import', {
      method: 'POST',
      body: payload,
      timeoutMs: 30000,
    })

    expect(data).toEqual({ importId: 'imp-1' })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/sessions/import')
    expect(init.method).toBe('POST')
    expect(init.headers).toEqual({
      Accept: 'application/json',
      'Content-Type': 'application/json',
    })
    expect(init.body).toBe(JSON.stringify(payload))
  })

  it('二进制请求体（Blob）原样上传并设置 application/octet-stream', async () => {
    const blob = new Blob(['zip-bytes'], { type: 'application/zip' })
    fetchMock.mockResolvedValue(
      makeResponse({ ok: true, status: 201, body: JSON.stringify({ importId: 'imp-2' }) }),
    )

    const data = await request('/sessions/convert?filename=logs.zip', {
      method: 'POST',
      body: blob,
    })

    expect(data).toEqual({ importId: 'imp-2' })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/sessions/convert?filename=logs.zip')
    expect(init.headers).toEqual({
      Accept: 'application/json',
      'Content-Type': 'application/octet-stream',
    })
    expect(init.body).toBe(blob)
  })
})
