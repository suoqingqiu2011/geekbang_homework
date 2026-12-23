/**
 * 领域层：展示格式化纯函数（无 Vue/Pinia/DOM 依赖）。
 * 职责：时长、时间戳、偏移、Token、吞吐量与相对时间格式化；缺失/无效输入统一返回 '—'。
 * 依据：design/05-frontend-design.md §5.2、§5.3.6；由 TASK-001 WP-002 实现。
 */

const EMPTY_TEXT = '—'

/**
 * 将 ISO 字符串或 epoch 毫秒转换为有限时间戳；无效返回 null。
 * @param {string | number | null | undefined} isoOrMs
 * @returns {number | null}
 */
function toTimestamp(isoOrMs) {
  if (typeof isoOrMs === 'number') {
    return Number.isFinite(isoOrMs) ? isoOrMs : null
  }
  if (typeof isoOrMs === 'string') {
    const trimmed = isoOrMs.trim()
    if (trimmed === '') return null
    const ts = Date.parse(trimmed)
    return Number.isFinite(ts) ? ts : null
  }
  return null
}

/**
 * 数字补零。
 * @param {number} value
 * @param {number} [length]
 * @returns {string}
 */
function pad(value, length = 2) {
  return String(value).padStart(length, '0')
}

/**
 * 按本地时区格式化日期 YYYY-MM-DD。
 * @param {number} ts epoch 毫秒
 * @returns {string}
 */
function formatLocalDate(ts) {
  const date = new Date(ts)
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/**
 * 格式化时长。
 * @param {number | null | undefined} ms
 * @returns {string}
 */
export function formatDuration(ms) {
  if (typeof ms !== 'number' || !Number.isFinite(ms)) return EMPTY_TEXT
  const value = Math.max(0, ms)
  if (value < 1000) return `${Math.round(value)} ms`
  if (value < 60000) return `${(value / 1000).toFixed(2)} 秒`
  const minutes = Math.floor(value / 60000)
  const seconds = Math.floor((value % 60000) / 1000)
  return `${minutes} 分 ${pad(seconds)} 秒`
}

/**
 * 格式化时间戳为本地时区 YYYY-MM-DD HH:mm:ss.SSS。
 * @param {string | number | null | undefined} isoOrMs
 * @returns {string}
 */
export function formatTimestamp(isoOrMs) {
  const ts = toTimestamp(isoOrMs)
  if (ts === null) return EMPTY_TEXT
  const date = new Date(ts)
  const datePart = `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
  const timePart = `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
  return `${datePart} ${timePart}.${pad(date.getMilliseconds(), 3)}`
}

/**
 * 格式化相对会话开始的偏移（+mm:ss.SSS / -mm:ss.SSS）。
 * @param {number | null | undefined} ms
 * @returns {string}
 */
export function formatOffset(ms) {
  if (typeof ms !== 'number' || !Number.isFinite(ms)) return EMPTY_TEXT
  const sign = ms < 0 ? '-' : '+'
  const abs = Math.abs(ms)
  const minutes = Math.floor(abs / 60000)
  const seconds = Math.floor((abs % 60000) / 1000)
  const millis = Math.floor(abs % 1000)
  return `${sign}${pad(minutes)}:${pad(seconds)}.${pad(millis, 3)}`
}

/**
 * 格式化 Token 数量（N tok）。
 * @param {number | null | undefined} n
 * @returns {string}
 */
export function formatToken(n) {
  if (typeof n !== 'number' || !Number.isFinite(n)) return EMPTY_TEXT
  return `${Math.round(n)} tok`
}

/**
 * 格式化吞吐量（X.X tok/s）。
 * @param {number | null | undefined} v
 * @returns {string}
 */
export function formatThroughput(v) {
  if (typeof v !== 'number' || !Number.isFinite(v)) return EMPTY_TEXT
  return `${v.toFixed(1)} tok/s`
}

/**
 * 格式化相对时间（刚刚 / N 分钟前 / N 小时前 / N 天前 / YYYY-MM-DD）。
 * @param {string | number | null | undefined} isoOrMs
 * @param {number} [now] 当前时间戳（由调用方显式传入，便于测试）
 * @returns {string}
 */
export function formatRelativeTime(isoOrMs, now) {
  const ts = toTimestamp(isoOrMs)
  if (ts === null) return EMPTY_TEXT
  const current = typeof now === 'number' && Number.isFinite(now) ? now : Date.now()
  const diff = current - ts
  if (diff < 60000) return '刚刚'
  if (diff < 3600000) return `${Math.floor(diff / 60000)} 分钟前`
  if (diff < 86400000) return `${Math.floor(diff / 3600000)} 小时前`
  if (diff < 2592000000) return `${Math.floor(diff / 86400000)} 天前`
  return formatLocalDate(ts)
}
