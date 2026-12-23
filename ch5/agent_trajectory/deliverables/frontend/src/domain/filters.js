/**
 * 领域层：调用过滤与轮次分组（纯函数，无 Vue/Pinia/DOM 依赖，不修改入参）。
 * 职责：关键词（id/name/summary/type 不区分大小写子串）/类型/状态过滤，按轮次分组并统计匹配数。
 * 依据：design/05-frontend-design.md §5.2、§5.3.5；由 TASK-001 WP-002 实现。
 */

const CALL_TYPES = ['user', 'llm', 'tool', 'system']
const CALL_STATUSES = ['success', 'error', 'cancelled', 'running']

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
 * 过滤枚举值：仅保留合法枚举并去重。
 * @param {unknown} values
 * @param {string[]} allowed
 * @returns {string[]}
 */
function normalizeEnumFilter(values, allowed) {
  if (!Array.isArray(values)) return []
  const result = []
  for (const value of values) {
    if (typeof value === 'string' && allowed.includes(value) && !result.includes(value)) {
      result.push(value)
    }
  }
  return result
}

/**
 * 计算某个调用用于轮次耗时的结束时间：
 * endAt ?? (startAt != null && durationMs != null ? startAt + durationMs : startAt)。
 * @param {Object} vm
 * @returns {number | null}
 */
function resolveVmEnd(vm) {
  if (isFiniteNumber(vm.endAt)) return vm.endAt
  if (isFiniteNumber(vm.startAt)) {
    return isFiniteNumber(vm.durationMs) ? vm.startAt + vm.durationMs : vm.startAt
  }
  return null
}

/**
 * 统计每轮全部调用（过滤前）的最早 startAt 到最晚结束时间的跨度。
 * @param {Array<Object>} callVMs
 * @returns {Map<number, number>}
 */
function computeRoundDurations(callVMs) {
  const stats = new Map()
  for (const vm of callVMs) {
    if (!isPlainObject(vm)) continue
    const key = vm.round
    let entry = stats.get(key)
    if (!entry) {
      entry = { minStart: Infinity, maxEnd: -Infinity }
      stats.set(key, entry)
    }
    if (isFiniteNumber(vm.startAt) && vm.startAt < entry.minStart) {
      entry.minStart = vm.startAt
    }
    const end = resolveVmEnd(vm)
    if (end !== null && end > entry.maxEnd) {
      entry.maxEnd = end
    }
  }
  const durations = new Map()
  for (const [round, entry] of stats) {
    if (entry.minStart === Infinity || entry.maxEnd === -Infinity) {
      durations.set(round, 0)
    } else {
      durations.set(round, Math.max(0, entry.maxEnd - entry.minStart))
    }
  }
  return durations
}

/**
 * 过滤调用并按轮次分组。
 * @param {Array<Object>} callVMs 会话完整调用视图模型（已排序）
 * @param {{ query?: string, types?: string[], statuses?: string[] }} [filters]
 * @returns {{ groups: Array<{ round: number, title?: string | null, calls: Array<Object>, roundDurationMs: number }>, matchedCount: number, totalCount: number }}
 */
export function filterCalls(callVMs, filters = {}) {
  const list = Array.isArray(callVMs) ? callVMs : []
  const options = isPlainObject(filters) ? filters : {}
  const q = String(options.query ?? '')
    .trim()
    .toLowerCase()
  const typeFilter = normalizeEnumFilter(options.types, CALL_TYPES)
  const statusFilter = normalizeEnumFilter(options.statuses, CALL_STATUSES)
  const roundDurations = computeRoundDurations(list)

  const groupMap = new Map()
  let matchedCount = 0

  for (const vm of list) {
    if (!isPlainObject(vm)) continue
    if (typeFilter.length > 0 && !typeFilter.includes(vm.type)) continue
    if (statusFilter.length > 0 && !statusFilter.includes(vm.status)) continue
    if (q !== '') {
      const fields = [vm.id, vm.name, vm.summary, vm.type]
      const matched = fields.some((value) => String(value ?? '').toLowerCase().includes(q))
      if (!matched) continue
    }
    matchedCount += 1
    let bucket = groupMap.get(vm.round)
    if (!bucket) {
      bucket = []
      groupMap.set(vm.round, bucket)
    }
    bucket.push(vm)
  }

  const rounds = [...groupMap.keys()].sort((a, b) => {
    const na = isFiniteNumber(a) ? a : 0
    const nb = isFiniteNumber(b) ? b : 0
    return na - nb
  })
  const groups = rounds.map((round) => ({
    round,
    calls: groupMap.get(round),
    roundDurationMs: roundDurations.get(round) ?? 0,
  }))

  return { groups, matchedCount, totalCount: list.length }
}
