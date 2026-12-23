/**
 * 通用 fetch 封装：统一基址、超时、响应解析与错误归一化。
 * 依据：design/05-frontend-design.md §5.1.1、04-api-design.md §7/§8。
 * 约束：不记录请求体/响应体；不依赖任何第三方 HTTP 库。
 */

const API_BASE = '/api/v1'
const DEFAULT_TIMEOUT_MS = 15000

const STATUS_FALLBACK_CODES = {
  400: 'INVALID_JSON',
  403: 'READONLY_SESSION',
  404: 'NOT_FOUND',
  409: 'DUPLICATE_SESSION_ID',
  413: 'PAYLOAD_TOO_LARGE',
  422: 'VALIDATION_ERROR',
  500: 'INTERNAL_ERROR',
}

/**
 * 构造归一化错误对象。
 * @param {number} status HTTP 状态码；网络/超时/未知错误为 0
 * @param {string} code 稳定错误码
 * @param {string} message 可读错误信息
 * @param {Array<{ path: string, message: string }>} [details]
 * @returns {{ status: number, code: string, message: string, details: Array<{ path: string, message: string }> }}
 */
function createError(status, code, message, details = []) {
  return { status, code, message, details }
}

/**
 * 归一化错误明细为 { path, message } 数组；非数组返回 []。
 * @param {unknown} details
 * @returns {Array<{ path: string, message: string }>}
 */
function normalizeDetails(details) {
  if (!Array.isArray(details)) {
    return []
  }
  return details.map((item) => ({
    path: typeof item?.path === 'string' ? item.path : '',
    message: typeof item?.message === 'string' ? item.message : '',
  }))
}

/**
 * 判断是否为二进制请求体（Blob/File/ArrayBuffer/TypedArray），用于日志文件原样上传。
 * @param {unknown} body
 * @returns {boolean}
 */
function isBinaryBody(body) {
  if (typeof Blob !== 'undefined' && body instanceof Blob) return true
  if (
    typeof ArrayBuffer !== 'undefined' &&
    (body instanceof ArrayBuffer || ArrayBuffer.isView(body))
  ) {
    return true
  }
  return false
}

/**
 * 发送请求并归一化响应/错误。
 * @param {string} path 以 / 开头的接口路径（相对 /api/v1）
 * @param {{ method?: string, body?: unknown, timeoutMs?: number }} [options]
 * @returns {Promise<any>} 解析后的响应数据；空响应返回 null
 * @throws {{ status: number, code: string, message: string, details: Array<{ path: string, message: string }> }}
 */
export async function request(path, options = {}) {
  const { method = 'GET', body, timeoutMs = DEFAULT_TIMEOUT_MS } = options
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)

  try {
    const headers = { Accept: 'application/json' }
    const init = { method, headers, signal: controller.signal }
    if (body !== undefined) {
      if (isBinaryBody(body)) {
        // 二进制体（DSH 日志 zip/jsonl）原样上传，不做 JSON 序列化
        headers['Content-Type'] = 'application/octet-stream'
        init.body = body
      } else {
        headers['Content-Type'] = 'application/json'
        try {
          init.body = JSON.stringify(body)
        } catch {
          throw createError(0, 'UNKNOWN_ERROR', '发生未知错误')
        }
      }
    }

    let response
    try {
      response = await fetch(API_BASE + path, init)
    } catch (error) {
      if (error && error.name === 'AbortError') {
        throw createError(0, 'TIMEOUT', '请求超时，请稍后重试')
      }
      throw createError(0, 'NETWORK_ERROR', '无法连接后端服务，请确认服务已在 127.0.0.1:8000 启动')
    }

    let text
    try {
      text = await response.text()
    } catch (error) {
      if (error && error.name === 'AbortError') {
        throw createError(0, 'TIMEOUT', '请求超时，请稍后重试')
      }
      throw createError(0, 'UNKNOWN_ERROR', '发生未知错误')
    }

    if (!response.ok) {
      let parsed = null
      if (text) {
        try {
          parsed = JSON.parse(text)
        } catch {
          parsed = null
        }
      }
      const errorBody = parsed && typeof parsed === 'object' ? parsed.error : null
      if (errorBody && typeof errorBody === 'object') {
        const code =
          typeof errorBody.code === 'string' && errorBody.code
            ? errorBody.code
            : STATUS_FALLBACK_CODES[response.status] || 'HTTP_ERROR'
        const message =
          typeof errorBody.message === 'string' && errorBody.message
            ? errorBody.message
            : `请求失败（HTTP ${response.status}）`
        throw createError(response.status, code, message, normalizeDetails(errorBody.details))
      }
      throw createError(
        response.status,
        STATUS_FALLBACK_CODES[response.status] || 'HTTP_ERROR',
        `请求失败（HTTP ${response.status}）`,
        [],
      )
    }

    if (!text || text.trim() === '') {
      return null
    }

    try {
      return JSON.parse(text)
    } catch {
      throw createError(response.status, 'INVALID_RESPONSE', '服务端返回了无法解析的数据')
    }
  } catch (error) {
    if (error && typeof error === 'object' && typeof error.code === 'string' && 'status' in error) {
      throw error
    }
    throw createError(0, 'UNKNOWN_ERROR', '发生未知错误')
  } finally {
    clearTimeout(timer)
  }
}
