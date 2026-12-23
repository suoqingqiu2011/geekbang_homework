/**
 * 领域层：会话摘要统计（纯函数，无 Vue/Pinia/DOM 依赖，不修改入参）。
 * 职责：计算 totalDurationMs、roundCount、callCount、statusCounts、typeCounts、tokenTotal。
 * 依据：design/05-frontend-design.md §5.2、§5.3.2；由 TASK-001 WP-002 实现。
 */

const STATUS_KEYS = ['success', 'error', 'cancelled', 'running']
const TYPE_KEYS = ['user', 'llm', 'tool', 'system']

/**
 * 判断是否为普通对象（排除 null 与数组）。
 * @param {unknown} value
 * @returns {boolean}
 */
function isPlainObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

/**
 * 解析 ISO 时间字符串为 epoch 毫秒；无效返回 null。
 * @param {unknown} value
 * @returns {number | null}
 */
export function parseIsoTimestamp(value) {
  if (typeof value !== 'string') return null
  const trimmed = value.trim()
  if (trimmed === '') return null
  const ts = Date.parse(trimmed)
  return Number.isFinite(ts) ? ts : null
}

/**
 * 判断是否为有限数字。
 * @param {unknown} value
 * @returns {boolean}
 */
function isFiniteNumber(value) {
  return typeof value === 'number' && Number.isFinite(value)
}

/**
 * 计算会话总运行时长（与 buildCallViewModels 同源）。
 * 优先 session.endTime - session.startTime（均有效且结果 ≥0）；
 * 否则回退为 max(call.endTime) - min(call.startTime)（仅统计有效时间戳的调用）；
 * 两者均无效返回 0；结果向下取整且不小于 0。
 * @param {Object} session 原始 Session 对象
 * @returns {number}
 */
export function resolveSessionTotalDurationMs(session) {
  if (!isPlainObject(session)) return 0
  const sessionStart = parseIsoTimestamp(session.startTime)
  const sessionEnd = parseIsoTimestamp(session.endTime)
  if (sessionStart !== null && sessionEnd !== null && sessionEnd - sessionStart >= 0) {
    return Math.floor(sessionEnd - sessionStart)
  }
  const calls = Array.isArray(session.calls) ? session.calls : []
  let minStart = Infinity
  let maxEnd = -Infinity
  for (const call of calls) {
    if (!isPlainObject(call)) continue
    const startAt = parseIsoTimestamp(call.startTime)
    if (startAt !== null && startAt < minStart) minStart = startAt
    const endAt = parseIsoTimestamp(call.endTime)
    if (endAt !== null && endAt > maxEnd) maxEnd = endAt
  }
  if (minStart === Infinity || maxEnd === -Infinity) return 0
  const span = maxEnd - minStart
  return span > 0 ? Math.floor(span) : 0
}

/**
 * 计算会话摘要。
 * @param {Object} session 原始 Session 对象（可缺失可选字段）
 * @returns {{
 *   totalDurationMs: number,
 *   roundCount: number,
 *   callCount: number,
 *   statusCounts: { success: number, error: number, cancelled: number, running: number },
 *   typeCounts: { user: number, llm: number, tool: number, system: number },
 *   tokenTotal: number
 * }}
 */
export function computeSessionSummary(session) {
  const statusCounts = {}
  for (const key of STATUS_KEYS) statusCounts[key] = 0
  const typeCounts = {}
  for (const key of TYPE_KEYS) typeCounts[key] = 0
  const emptySummary = {
    totalDurationMs: 0,
    roundCount: 0,
    callCount: 0,
    statusCounts,
    typeCounts,
    tokenTotal: 0,
  }
  if (!isPlainObject(session)) return emptySummary

  const calls = Array.isArray(session.calls) ? session.calls : []
  const rounds = new Set()
  let tokenTotal = 0

  for (const call of calls) {
    if (!isPlainObject(call)) continue
    if (isFiniteNumber(call.round)) rounds.add(call.round)
    if (typeof call.status === 'string' && Object.prototype.hasOwnProperty.call(statusCounts, call.status)) {
      statusCounts[call.status] += 1
    }
    if (typeof call.type === 'string' && Object.prototype.hasOwnProperty.call(typeCounts, call.type)) {
      typeCounts[call.type] += 1
    }
    const usage = isPlainObject(call.tokenUsage) ? call.tokenUsage : null
    if (usage && isFiniteNumber(usage.total) && usage.total >= 0) {
      tokenTotal += usage.total
    }
  }

  return {
    totalDurationMs: resolveSessionTotalDurationMs(session),
    roundCount: rounds.size,
    callCount: calls.length,
    statusCounts,
    typeCounts,
    tokenTotal,
  }
}
