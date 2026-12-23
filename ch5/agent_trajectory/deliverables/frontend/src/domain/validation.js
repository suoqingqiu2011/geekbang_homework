/**
 * 领域层：数据集校验与加载（纯函数，无 Vue/Pinia/DOM 依赖，不修改入参）。
 * 职责：结构/枚举/时间/一致性/引用完整性校验；统一加载入口（校验 + 会话摘要）。
 * 依据：design/05-frontend-design.md §5.2、§5.3.1；由 TASK-001 WP-002 实现。
 */

import { computeSessionSummary, parseIsoTimestamp } from './metrics.js'
import { resolveCallRelations } from './tree.js'

const SESSION_STATUSES = ['success', 'failed', 'cancelled', 'running']
const CALL_TYPES = ['user', 'llm', 'tool', 'system']
const CALL_STATUSES = ['success', 'error', 'cancelled', 'running']
const TIMING_KEYS = ['timeToFirstTokenMs', 'generationMs', 'throughputTokPerSec']
const ISO_PATTERN = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}(?:Z|[+-]\d{2}:\d{2})$/

/**
 * 判断是否为普通对象（排除 null 与数组）。
 * @param {unknown} value
 * @returns {boolean}
 */
function isPlainObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

/**
 * 判断是否为非空字符串（去除空白后非空）。
 * @param {unknown} value
 * @returns {boolean}
 */
function isNonEmptyString(value) {
  return typeof value === 'string' && value.trim() !== ''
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
 * 判断是否为大于等于 0 的有限数字。
 * @param {unknown} value
 * @returns {boolean}
 */
function isNonNegativeNumber(value) {
  return isFiniteNumber(value) && value >= 0
}

/**
 * 判断是否为大于等于 min 的整数。
 * @param {unknown} value
 * @param {number} min
 * @returns {boolean}
 */
function isIntegerAtLeast(value, min) {
  return typeof value === 'number' && Number.isInteger(value) && value >= min
}

/**
 * 判断是否为合法的 ISO 8601 时间字符串（带时区偏移、毫秒精度且可解析）。
 * @param {unknown} value
 * @returns {boolean}
 */
function isValidIsoString(value) {
  if (typeof value !== 'string') return false
  const trimmed = value.trim()
  if (!ISO_PATTERN.test(trimmed)) return false
  return parseIsoTimestamp(trimmed) !== null
}

/**
 * 校验 error 字段（status === 'error' 时必填）。
 * @param {Object} call
 * @param {string} prefix
 * @param {Array<{ path: string, message: string }>} errors
 */
function validateCallError(call, prefix, errors) {
  const error = call.error
  if (error == null) {
    if (call.status === 'error') {
      errors.push({ path: `${prefix}.error`, message: 'status 为 error 时必须提供 error 对象' })
    }
    return
  }
  if (!isPlainObject(error)) {
    errors.push({ path: `${prefix}.error`, message: 'error 必须为对象' })
    return
  }
  if (!isNonEmptyString(error.code)) {
    errors.push({ path: `${prefix}.error.code`, message: 'error.code 必须为非空字符串' })
  }
  if (!isNonEmptyString(error.message)) {
    errors.push({ path: `${prefix}.error.message`, message: 'error.message 必须为非空字符串' })
  }
  if (error.detail != null && typeof error.detail !== 'string') {
    errors.push({ path: `${prefix}.error.detail`, message: 'error.detail 必须为字符串' })
  }
}

/**
 * 校验 tokenUsage 可选字段。
 * @param {unknown} tokenUsage
 * @param {string} prefix
 * @param {Array<{ path: string, message: string }>} errors
 */
function validateTokenUsage(tokenUsage, prefix, errors) {
  if (tokenUsage == null) return
  if (!isPlainObject(tokenUsage)) {
    errors.push({ path: `${prefix}.tokenUsage`, message: 'tokenUsage 必须为对象' })
    return
  }
  if (!isNonNegativeNumber(tokenUsage.total)) {
    errors.push({
      path: `${prefix}.tokenUsage.total`,
      message: 'tokenUsage.total 必须为大于等于 0 的有限数字',
    })
  }
  for (const key of ['input', 'output']) {
    if (tokenUsage[key] != null && !isNonNegativeNumber(tokenUsage[key])) {
      errors.push({
        path: `${prefix}.tokenUsage.${key}`,
        message: `tokenUsage.${key} 必须为大于等于 0 的有限数字`,
      })
    }
  }
}

/**
 * 校验 timing 可选字段。
 * @param {unknown} timing
 * @param {string} prefix
 * @param {Array<{ path: string, message: string }>} errors
 */
function validateTiming(timing, prefix, errors) {
  if (timing == null) return
  if (!isPlainObject(timing)) {
    errors.push({ path: `${prefix}.timing`, message: 'timing 必须为对象' })
    return
  }
  for (const key of TIMING_KEYS) {
    if (timing[key] != null && !isNonNegativeNumber(timing[key])) {
      errors.push({
        path: `${prefix}.timing.${key}`,
        message: `timing.${key} 必须为大于等于 0 的有限数字`,
      })
    }
  }
}

/**
 * 校验单个会话（含调用列表与告警）。
 * @param {unknown} session
 * @param {number} sessionIndex
 * @param {Set<string>} workspaceIds
 * @param {Set<string>} sessionIds
 * @param {Array<{ path: string, message: string }>} errors
 * @param {Array<{ path: string, message: string }>} warnings
 */
function validateSession(session, sessionIndex, workspaceIds, sessionIds, errors, warnings) {
  const prefix = `sessions[${sessionIndex}]`
  if (!isPlainObject(session)) {
    errors.push({ path: prefix, message: '会话必须为对象' })
    return
  }

  // 必填字段
  if (!isNonEmptyString(session.id)) {
    errors.push({ path: `${prefix}.id`, message: 'id 必须为非空字符串' })
  } else if (sessionIds.has(session.id)) {
    errors.push({ path: `${prefix}.id`, message: `会话 id "${session.id}" 重复` })
  } else {
    sessionIds.add(session.id)
  }

  if (!isNonEmptyString(session.workspaceId)) {
    errors.push({ path: `${prefix}.workspaceId`, message: 'workspaceId 必须为非空字符串' })
  } else if (!workspaceIds.has(session.workspaceId)) {
    errors.push({
      path: `${prefix}.workspaceId`,
      message: `workspaceId 引用的工作区 "${session.workspaceId}" 不存在`,
    })
  }

  for (const field of ['title', 'agent', 'model']) {
    if (!isNonEmptyString(session[field])) {
      errors.push({ path: `${prefix}.${field}`, message: `${field} 必须为非空字符串` })
    }
  }

  if (!SESSION_STATUSES.includes(session.status)) {
    errors.push({
      path: `${prefix}.status`,
      message: 'status 必须为 success/failed/cancelled/running 之一',
    })
  }

  let sessionStartMs = null
  if (!isValidIsoString(session.startTime)) {
    errors.push({
      path: `${prefix}.startTime`,
      message: 'startTime 必须为合法的 ISO 8601 时间字符串（带时区偏移与毫秒精度）',
    })
  } else {
    sessionStartMs = parseIsoTimestamp(session.startTime)
  }

  let sessionEndMs = null
  if (!isValidIsoString(session.endTime)) {
    errors.push({
      path: `${prefix}.endTime`,
      message: 'endTime 必须为合法的 ISO 8601 时间字符串（带时区偏移与毫秒精度）',
    })
  } else {
    sessionEndMs = parseIsoTimestamp(session.endTime)
    if (sessionStartMs !== null && sessionEndMs !== null && sessionEndMs < sessionStartMs) {
      errors.push({ path: `${prefix}.endTime`, message: 'endTime 不得早于 startTime' })
    }
  }

  if (session.totalDurationMs != null && !isNonNegativeNumber(session.totalDurationMs)) {
    errors.push({
      path: `${prefix}.totalDurationMs`,
      message: 'totalDurationMs 必须为大于等于 0 的有限数字',
    })
  }

  // rounds 可选
  if (session.rounds != null) {
    if (!Array.isArray(session.rounds)) {
      errors.push({ path: `${prefix}.rounds`, message: 'rounds 必须为数组' })
    } else {
      session.rounds.forEach((item, index) => {
        const roundPrefix = `${prefix}.rounds[${index}]`
        if (!isPlainObject(item)) {
          errors.push({ path: roundPrefix, message: '轮次必须为对象' })
          return
        }
        if (!isIntegerAtLeast(item.round, 1)) {
          errors.push({ path: `${roundPrefix}.round`, message: 'round 必须为大于等于 1 的整数' })
        }
      })
    }
  }

  // calls 必填
  if (!Array.isArray(session.calls)) {
    errors.push({ path: `${prefix}.calls`, message: 'calls 必须为数组' })
    return
  }

  const callIds = new Set()
  const seqs = new Set()
  const actualRounds = new Set()
  const calls = session.calls

  for (let index = 0; index < calls.length; index += 1) {
    const call = calls[index]
    const callPrefix = `${prefix}.calls[${index}]`
    if (!isPlainObject(call)) {
      errors.push({ path: callPrefix, message: '调用必须为对象' })
      continue
    }

    // 必填字段
    if (!isNonEmptyString(call.id)) {
      errors.push({ path: `${callPrefix}.id`, message: 'id 必须为非空字符串' })
    } else if (callIds.has(call.id)) {
      errors.push({ path: `${callPrefix}.id`, message: `调用 id "${call.id}" 在会话内重复` })
    } else {
      callIds.add(call.id)
    }

    if (call.parentId === undefined) {
      errors.push({ path: `${callPrefix}.parentId`, message: '缺少必填字段 parentId' })
    } else if (call.parentId !== null && typeof call.parentId !== 'string') {
      errors.push({ path: `${callPrefix}.parentId`, message: 'parentId 必须为字符串或 null' })
    }

    if (!isIntegerAtLeast(call.round, 1)) {
      errors.push({ path: `${callPrefix}.round`, message: 'round 必须为大于等于 1 的整数' })
    } else {
      actualRounds.add(call.round)
    }

    if (!isIntegerAtLeast(call.seq, 1)) {
      errors.push({ path: `${callPrefix}.seq`, message: 'seq 必须为正整数' })
    } else if (seqs.has(call.seq)) {
      errors.push({ path: `${callPrefix}.seq`, message: `seq ${call.seq} 在会话内重复` })
    } else {
      seqs.add(call.seq)
    }

    if (!CALL_TYPES.includes(call.type)) {
      errors.push({ path: `${callPrefix}.type`, message: 'type 必须为 user/llm/tool/system 之一' })
    }
    if (!CALL_STATUSES.includes(call.status)) {
      errors.push({
        path: `${callPrefix}.status`,
        message: 'status 必须为 success/error/cancelled/running 之一',
      })
    }
    if (!isNonEmptyString(call.name)) {
      errors.push({ path: `${callPrefix}.name`, message: 'name 必须为非空字符串' })
    }
    if (typeof call.summary !== 'string') {
      errors.push({ path: `${callPrefix}.summary`, message: 'summary 必须为字符串' })
    }

    let callStartMs = null
    if (!isValidIsoString(call.startTime)) {
      errors.push({
        path: `${callPrefix}.startTime`,
        message: 'startTime 必须为合法的 ISO 8601 时间字符串（带时区偏移与毫秒精度）',
      })
    } else {
      callStartMs = parseIsoTimestamp(call.startTime)
    }

    // 可选字段
    if (call.turn != null && !isIntegerAtLeast(call.turn, 1)) {
      errors.push({ path: `${callPrefix}.turn`, message: 'turn 必须为大于等于 1 的整数' })
    }

    let callEndMs = null
    if (call.endTime != null) {
      if (!isValidIsoString(call.endTime)) {
        errors.push({
          path: `${callPrefix}.endTime`,
          message: 'endTime 必须为合法的 ISO 8601 时间字符串（带时区偏移与毫秒精度）',
        })
      } else {
        callEndMs = parseIsoTimestamp(call.endTime)
        if (callStartMs !== null && callEndMs !== null && callEndMs < callStartMs) {
          errors.push({ path: `${callPrefix}.endTime`, message: 'endTime 不得早于 startTime' })
        }
      }
    }

    if (call.durationMs != null && !isNonNegativeNumber(call.durationMs)) {
      errors.push({
        path: `${callPrefix}.durationMs`,
        message: 'durationMs 必须为大于等于 0 的有限数字',
      })
    }

    validateCallError(call, callPrefix, errors)
    validateTokenUsage(call.tokenUsage, callPrefix, errors)
    validateTiming(call.timing, callPrefix, errors)

    if (call.preview != null && typeof call.preview !== 'string') {
      errors.push({ path: `${callPrefix}.preview`, message: 'preview 必须为字符串' })
    }
    if (call.raw != null && !(typeof call.raw === 'string' || isPlainObject(call.raw))) {
      errors.push({ path: `${callPrefix}.raw`, message: 'raw 必须为对象或字符串' })
    }

    // 告警：summary 超长或含换行
    if (typeof call.summary === 'string') {
      const reasons = []
      if (call.summary.length > 200) reasons.push('超过 200 字符')
      if (/[\r\n]/.test(call.summary)) reasons.push('包含换行')
      if (reasons.length > 0) {
        warnings.push({ path: `${callPrefix}.summary`, message: `summary ${reasons.join('且')}` })
      }
    }

    // 告警：调用 startTime 落在会话 [startTime, endTime] 之外
    if (callStartMs !== null && sessionStartMs !== null && sessionEndMs !== null) {
      if (callStartMs < sessionStartMs || callStartMs > sessionEndMs) {
        warnings.push({
          path: `${callPrefix}.startTime`,
          message: '调用 startTime 落在会话 [startTime, endTime] 范围之外',
        })
      }
    }

    // 告警：durationMs 与 endTime - startTime 不一致（差值 > 1ms）
    if (
      call.durationMs != null &&
      isNonNegativeNumber(call.durationMs) &&
      callStartMs !== null &&
      callEndMs !== null
    ) {
      const diff = Math.abs(call.durationMs - (callEndMs - callStartMs))
      if (diff > 1) {
        warnings.push({
          path: `${callPrefix}.durationMs`,
          message: `durationMs 与 endTime - startTime 不一致（差值 ${Math.round(diff)} ms），将按时间戳计算`,
        })
      }
    }
  }

  // 告警：round 跳号（未从 1 连续递增）
  const warnedGaps = new Set()
  for (let index = 0; index < calls.length; index += 1) {
    const call = calls[index]
    if (!isPlainObject(call) || !isIntegerAtLeast(call.round, 1)) continue
    if (call.round > 1 && !actualRounds.has(call.round - 1)) {
      const gap = call.round - 1
      if (!warnedGaps.has(gap)) {
        warnedGaps.add(gap)
        warnings.push({
          path: `${prefix}.calls[${index}].round`,
          message: `调用 round 未从 1 连续递增（缺少第 ${gap} 轮）`,
        })
      }
    }
  }

  // 告警：rounds[].round 与调用实际轮次不匹配
  if (Array.isArray(session.rounds)) {
    const declaredRounds = new Set()
    session.rounds.forEach((item, index) => {
      if (!isPlainObject(item) || !isIntegerAtLeast(item.round, 1)) return
      declaredRounds.add(item.round)
      if (!actualRounds.has(item.round)) {
        warnings.push({
          path: `${prefix}.rounds[${index}].round`,
          message: `rounds 中的第 ${item.round} 轮在调用中不存在`,
        })
      }
    })
    const sortedActual = [...actualRounds].sort((a, b) => a - b)
    for (const round of sortedActual) {
      if (!declaredRounds.has(round)) {
        warnings.push({
          path: `${prefix}.rounds`,
          message: `调用中的第 ${round} 轮未在 rounds 中声明`,
        })
      }
    }
  }

  // 告警：parentId 语义违规降级（与 buildCallTree 同一套降级规则）
  const { parentById } = resolveCallRelations(calls)
  for (let index = 0; index < calls.length; index += 1) {
    const call = calls[index]
    if (!isPlainObject(call) || call.parentId == null) continue
    const resolved =
      typeof call.id === 'string' && call.id !== '' ? (parentById.get(call.id) ?? null) : null
    if (resolved !== call.parentId) {
      warnings.push({
        path: `${prefix}.calls[${index}].parentId`,
        message: 'parentId 指向不存在、晚于当前调用或形成环，已降级为根调用',
      })
    }
  }
}

/**
 * 校验原始数据集 JSON。
 * @param {unknown} raw 原始数据集 JSON（解析后的对象）
 * @returns {{ valid: boolean, errors: Array<{ path: string, message: string }>, warnings: Array<{ path: string, message: string }> }}
 */
export function validateTrajectory(raw) {
  const errors = []
  const warnings = []

  if (!isPlainObject(raw)) {
    errors.push({ path: '$', message: '数据集必须为 JSON 对象' })
    return { valid: false, errors, warnings }
  }

  // 顶层字段
  if (raw.schemaVersion !== '1.0') {
    errors.push({ path: 'schemaVersion', message: 'schemaVersion 必须为 "1.0"' })
  }
  if (!isValidIsoString(raw.generatedAt)) {
    errors.push({
      path: 'generatedAt',
      message: 'generatedAt 必须为合法的 ISO 8601 时间字符串（带时区偏移与毫秒精度）',
    })
  }

  // workspaces
  const workspaceIds = new Set()
  if (!Array.isArray(raw.workspaces)) {
    errors.push({ path: 'workspaces', message: 'workspaces 必须为非空数组' })
  } else if (raw.workspaces.length === 0) {
    errors.push({ path: 'workspaces', message: 'workspaces 不能为空数组' })
  } else {
    raw.workspaces.forEach((workspace, index) => {
      const prefix = `workspaces[${index}]`
      if (!isPlainObject(workspace)) {
        errors.push({ path: prefix, message: '工作区必须为对象' })
        return
      }
      if (!isNonEmptyString(workspace.id)) {
        errors.push({ path: `${prefix}.id`, message: 'id 必须为非空字符串' })
      } else if (workspaceIds.has(workspace.id)) {
        errors.push({ path: `${prefix}.id`, message: `工作区 id "${workspace.id}" 重复` })
      } else {
        workspaceIds.add(workspace.id)
      }
      if (!isNonEmptyString(workspace.name)) {
        errors.push({ path: `${prefix}.name`, message: 'name 必须为非空字符串' })
      }
    })
  }

  // sessions
  const sessionIds = new Set()
  if (!Array.isArray(raw.sessions)) {
    errors.push({ path: 'sessions', message: 'sessions 必须为非空数组' })
  } else if (raw.sessions.length === 0) {
    errors.push({ path: 'sessions', message: 'sessions 不能为空数组' })
  } else {
    raw.sessions.forEach((session, index) => {
      validateSession(session, index, workspaceIds, sessionIds, errors, warnings)
    })
  }

  return { valid: errors.length === 0, errors, warnings }
}

/**
 * 深拷贝 JSON 值，确保不修改入参且返回隔离的数据集。
 * @param {unknown} value
 * @returns {unknown}
 */
function cloneValue(value) {
  if (Array.isArray(value)) return value.map(cloneValue)
  if (isPlainObject(value)) {
    const result = {}
    for (const key of Object.keys(value)) {
      result[key] = cloneValue(value[key])
    }
    return result
  }
  return value
}

/**
 * 加载轨迹数据集：校验通过后构建规范化数据集并计算会话摘要。
 * @param {unknown} raw 原始数据集 JSON（接口返回或导入解析结果）
 * @returns {{
 *   dataset: Object | null,
 *   summaryBySession: Record<string, Object>,
 *   errors: Array<{ path: string, message: string }>,
 *   warnings: Array<{ path: string, message: string }>
 * }}
 */
export function loadTrajectory(raw) {
  const { valid, errors, warnings } = validateTrajectory(raw)
  if (!valid) {
    return { dataset: null, summaryBySession: {}, errors, warnings }
  }

  const dataset = cloneValue(raw)
  const summaryBySession = {}
  for (const session of dataset.sessions) {
    summaryBySession[session.id] = computeSessionSummary(session)
  }

  return { dataset, summaryBySession, errors: [], warnings }
}
