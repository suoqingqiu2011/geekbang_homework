/**
 * 领域层：调用视图模型构建（纯函数，无 Vue/Pinia/DOM 依赖，不修改入参）。
 * 职责：时间戳/时长/偏移/甘特比例 offsetRatio·widthRatio/深度/父子指针与可选字段归一化，
 * 输出按 round↑ → startAt↑ → seq↑ 排序的 CallVM 列表。
 * 依据：design/05-frontend-design.md §5.2、§5.3.4；由 TASK-001 WP-002 实现。
 */

import { buildCallTree, compareCalls } from './tree.js'
import { parseIsoTimestamp, resolveSessionTotalDurationMs } from './metrics.js'

/**
 * 判断是否为普通对象（排除 null 与数组）。
 * @param {unknown} value
 * @returns {boolean}
 */
function isPlainObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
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
 * 将数值夹紧到 [0, 1]，非有限数归 0。
 * @param {number} value
 * @returns {number}
 */
function clamp01(value) {
  if (!isFiniteNumber(value)) return 0
  if (value < 0) return 0
  if (value > 1) return 1
  return value
}

/**
 * 按 WP-002 时长口径解析调用持续时长。
 * @param {Object} call 原始调用
 * @param {number | null} startAt
 * @param {number | null} endAt
 * @returns {number | null}
 */
function resolveCallDuration(call, startAt, endAt) {
  const rawDuration = call.durationMs
  const hasDuration = isFiniteNumber(rawDuration) && rawDuration >= 0
  const hasSpan = startAt !== null && endAt !== null
  const span = hasSpan ? Math.max(0, endAt - startAt) : null

  if (hasDuration) {
    if (hasSpan) {
      // 规则 1：与时间戳差值 ≤1ms 时采用 call.durationMs；规则 2：不一致时按时间戳计算
      return Math.abs(rawDuration - (endAt - startAt)) <= 1 ? rawDuration : span
    }
    // 规则 4：durationMs 存在而 endTime 缺失时采用 call.durationMs
    return rawDuration
  }
  // 规则 3：durationMs 缺失且起止时间有效时按时间戳计算；规则 5：均缺失为 null
  return span
}

/**
 * 归一化错误信息。
 * @param {unknown} error
 * @returns {{ code: string, message: string, detail?: string } | null}
 */
function normalizeError(error) {
  if (error == null) return null
  if (!isPlainObject(error)) {
    return { code: '', message: typeof error === 'string' ? error : '' }
  }
  const normalized = {
    code: error.code ?? '',
    message: error.message ?? '',
  }
  if (typeof error.detail === 'string') normalized.detail = error.detail
  return normalized
}

/**
 * 归一化 timing 字段。
 * @param {unknown} timing
 * @returns {{ timeToFirstTokenMs: number | null, generationMs: number | null, throughputTokPerSec: number | null } | null}
 */
function normalizeTiming(timing) {
  if (!isPlainObject(timing)) return null
  return {
    timeToFirstTokenMs: timing.timeToFirstTokenMs ?? null,
    generationMs: timing.generationMs ?? null,
    throughputTokPerSec: timing.throughputTokPerSec ?? null,
  }
}

/**
 * 归一化 tokenUsage 字段。
 * @param {unknown} tokenUsage
 * @returns {{ input: number | null, output: number | null, total: number | null } | null}
 */
function normalizeTokenUsage(tokenUsage) {
  if (!isPlainObject(tokenUsage)) return null
  return {
    input: tokenUsage.input ?? null,
    output: tokenUsage.output ?? null,
    total: tokenUsage.total ?? null,
  }
}

/**
 * 构建会话的调用视图模型。
 * @param {Object} session 原始 Session 对象
 * @returns {Array<Object>} CallVM[]（按 round↑ → startAt↑ → seq↑ 排序）
 */
export function buildCallViewModels(session) {
  if (!isPlainObject(session)) return []
  const rawCalls = Array.isArray(session.calls) ? session.calls.filter((call) => isPlainObject(call)) : []
  if (rawCalls.length === 0) return []

  const tree = buildCallTree(session)

  // 由 childrenByParent 反推合法父 id，保证与 buildCallTree 完全一致
  const childToParent = new Map()
  for (const parentId of Object.keys(tree.childrenByParent)) {
    for (const childId of tree.childrenByParent[parentId]) {
      if (!childToParent.has(childId)) childToParent.set(childId, parentId)
    }
  }

  // 深度：从根向下 BFS，带已访问保护
  const depthById = new Map()
  const queue = []
  for (const rootId of tree.roots) {
    depthById.set(rootId, 0)
    queue.push(rootId)
  }
  let cursor = 0
  while (cursor < queue.length) {
    const parentId = queue[cursor]
    cursor += 1
    const parentDepth = depthById.get(parentId) ?? 0
    const children = tree.childrenByParent[parentId] ?? []
    for (const childId of children) {
      if (depthById.has(childId)) continue
      depthById.set(childId, parentDepth + 1)
      queue.push(childId)
    }
  }

  const totalDurationMs = resolveSessionTotalDurationMs(session)
  const sessionStart = parseIsoTimestamp(session.startTime)
  const sortedCalls = [...rawCalls].sort(compareCalls)

  return sortedCalls.map((call) => {
    const startAt = parseIsoTimestamp(call.startTime)
    const endAt = parseIsoTimestamp(call.endTime)
    const durationMs = resolveCallDuration(call, startAt, endAt)
    const startOffsetMs = startAt !== null && sessionStart !== null ? startAt - sessionStart : 0
    const offsetRatio =
      totalDurationMs > 0 && startAt !== null ? clamp01(startOffsetMs / totalDurationMs) : 0
    const widthRatio = totalDurationMs > 0 && durationMs !== null ? clamp01(durationMs / totalDurationMs) : 0
    const childrenIds = Array.isArray(tree.childrenByParent[call.id])
      ? [...tree.childrenByParent[call.id]]
      : []
    const tokenUsage = normalizeTokenUsage(call.tokenUsage)

    return {
      id: call.id,
      parentId: childToParent.get(call.id) ?? null,
      childrenIds,
      round: call.round,
      turn: call.turn ?? null,
      seq: call.seq,
      type: call.type,
      name: call.name,
      status: call.status,
      summary: call.summary ?? '',
      startAt,
      endAt,
      durationMs,
      startOffsetMs,
      offsetRatio,
      widthRatio,
      depth: depthById.get(call.id) ?? 0,
      tokenTotal: tokenUsage?.total ?? null,
      hasError: call.status === 'error' || call.error != null,
      error: normalizeError(call.error),
      preview: call.preview ?? null,
      raw: call.raw ?? null,
      timing: normalizeTiming(call.timing),
      tokenUsage,
    }
  })
}
