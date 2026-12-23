/**
 * 领域层：父子调用树构建（纯函数，无 Vue/Pinia/DOM 依赖，不修改入参）。
 * 职责：生成 roots 与 childrenByParent；非法父引用（不存在/自引用/父晚于子/成环）降级为根。
 * 依据：design/05-frontend-design.md §5.2、§5.3.3；由 TASK-001 WP-002 实现。
 */

import { parseIsoTimestamp } from './metrics.js'

/**
 * 判断是否为普通对象（排除 null 与数组）。
 * @param {unknown} value
 * @returns {boolean}
 */
function isPlainObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

/**
 * 读取有限数字，否则返回回退值。
 * @param {unknown} value
 * @param {number} fallback
 * @returns {number}
 */
function numericOr(value, fallback) {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback
}

/**
 * 按 WP-002 排序规则比较两个调用：
 * round↑ → startTime↑（null 排后，按其 seq 参与比较）→ seq↑ → id 字典序。
 * @param {Object} a
 * @param {Object} b
 * @returns {number}
 */
export function compareCalls(a, b) {
  const roundA = numericOr(a?.round, 0)
  const roundB = numericOr(b?.round, 0)
  if (roundA !== roundB) return roundA - roundB

  const startA = parseIsoTimestamp(a?.startTime)
  const startB = parseIsoTimestamp(b?.startTime)
  if (startA !== null && startB !== null) {
    if (startA !== startB) return startA - startB
  } else if (startA !== null) {
    return -1
  } else if (startB !== null) {
    return 1
  }

  const seqA = numericOr(a?.seq, 0)
  const seqB = numericOr(b?.seq, 0)
  if (seqA !== seqB) return seqA - seqB

  const idA = String(a?.id ?? '')
  const idB = String(b?.id ?? '')
  if (idA === idB) return 0
  return idA < idB ? -1 : 1
}

/**
 * 解析调用父子关系（供 buildCallTree 与 validateTrajectory 共用同一套降级规则）。
 * 合法父调用判定：parentId 非空、指向同会话存在且不同的调用、父 startTime 严格早于子 startTime、不成环。
 * @param {unknown} calls 原始调用数组
 * @returns {{ sortedCalls: Array<Object>, parentById: Map<string, string | null> }}
 */
export function resolveCallRelations(calls) {
  const list = Array.isArray(calls) ? calls.filter((call) => isPlainObject(call)) : []
  const byId = new Map()
  for (const call of list) {
    if (typeof call.id === 'string' && call.id !== '' && !byId.has(call.id)) {
      byId.set(call.id, call)
    }
  }

  const sortedCalls = [...list].sort(compareCalls)
  const parentById = new Map()

  for (const call of sortedCalls) {
    const id = call.id
    if (typeof id !== 'string' || id === '' || parentById.has(id)) continue
    let parentId = null
    const candidate = call.parentId
    if (typeof candidate === 'string' && candidate !== '' && candidate !== id && byId.has(candidate)) {
      const parentCall = byId.get(candidate)
      const parentStart = parseIsoTimestamp(parentCall.startTime)
      const childStart = parseIsoTimestamp(call.startTime)
      if (parentStart !== null && childStart !== null && parentStart < childStart) {
        parentId = candidate
      }
    }
    parentById.set(id, parentId)
  }

  // 成环处理：按排序顺序逐节点向上追溯祖先链，发现重复节点则将该节点降级为根，直至无环
  let changed = true
  while (changed) {
    changed = false
    for (const call of sortedCalls) {
      const id = call.id
      if (typeof id !== 'string' || id === '' || !parentById.has(id)) continue
      const firstParent = parentById.get(id)
      if (firstParent == null) continue
      const visited = new Set([id])
      let current = firstParent
      let hasCycle = false
      while (current != null) {
        if (visited.has(current)) {
          hasCycle = true
          break
        }
        visited.add(current)
        current = parentById.get(current) ?? null
      }
      if (hasCycle) {
        parentById.set(id, null)
        changed = true
      }
    }
  }

  return { sortedCalls, parentById }
}

/**
 * 构建调用父子树。
 * @param {Object} session 原始 Session 对象
 * @returns {{ roots: string[], childrenByParent: Record<string, string[]> }}
 */
export function buildCallTree(session) {
  const calls = isPlainObject(session) && Array.isArray(session.calls) ? session.calls : []
  if (calls.length === 0) return { roots: [], childrenByParent: {} }

  const { sortedCalls, parentById } = resolveCallRelations(calls)
  const roots = []
  const childrenByParent = {}
  const seen = new Set()

  for (const call of sortedCalls) {
    const id = call.id
    if (typeof id !== 'string' || id === '' || seen.has(id)) continue
    seen.add(id)
    const parentId = parentById.get(id) ?? null
    if (parentId == null) {
      roots.push(id)
    } else {
      if (!Object.prototype.hasOwnProperty.call(childrenByParent, parentId)) {
        childrenByParent[parentId] = []
      }
      childrenByParent[parentId].push(id)
    }
  }

  return { roots, childrenByParent }
}
