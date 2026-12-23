import { describe, expect, it } from 'vitest'
import { filterCalls } from '../../src/domain/filters.js'

function vm(overrides) {
  return {
    id: 'c',
    round: 1,
    type: 'user',
    status: 'success',
    name: 'name',
    summary: 'summary',
    startAt: 0,
    endAt: 1000,
    durationMs: 1000,
    ...overrides,
  }
}

function makeCallVMs() {
  return [
    vm({ id: 'c1', round: 1, type: 'user', status: 'success', name: '用户输入', summary: '排查支付回调超时', startAt: 0, endAt: 200, durationMs: 200 }),
    vm({ id: 'c2', round: 1, type: 'llm', status: 'success', name: 'deepseek-chat', summary: '分析问题', startAt: 250, endAt: 3000, durationMs: 2750 }),
    vm({ id: 'c3', round: 1, type: 'tool', status: 'error', name: 'read_file', summary: '读取失败', startAt: 3000, endAt: 3500, durationMs: 500 }),
    vm({ id: 'c4', round: 2, type: 'llm', status: 'running', name: 'deepseek-chat', summary: '生成中', startAt: 5000, endAt: null, durationMs: 1200 }),
    vm({ id: 'c5', round: 2, type: 'system', status: 'success', name: '心跳', summary: '心跳事件', startAt: 6500, endAt: null, durationMs: null }),
  ]
}

describe('filterCalls', () => {
  it('无过滤条件时按轮次升序分组并计算轮次耗时', () => {
    const callVMs = makeCallVMs()
    const result = filterCalls(callVMs)
    expect(result.totalCount).toBe(5)
    expect(result.matchedCount).toBe(5)
    expect(result.groups.map((group) => group.round)).toEqual([1, 2])
    expect(result.groups[0].calls.map((call) => call.id)).toEqual(['c1', 'c2', 'c3'])
    expect(result.groups[1].calls.map((call) => call.id)).toEqual(['c4', 'c5'])
    expect(result.groups[0].roundDurationMs).toBe(3500)
    expect(result.groups[1].roundDurationMs).toBe(1500)
    expect(result.groups[0].title).toBeUndefined()
    expect(Object.prototype.hasOwnProperty.call(result.groups[0], 'title')).toBe(false)
  })

  it('关键词 trim + 小写子串匹配 id/name/summary/type', () => {
    const callVMs = makeCallVMs()

    const byType = filterCalls(callVMs, { query: '  LLM  ' })
    expect(byType.matchedCount).toBe(2)
    expect(byType.groups.map((group) => group.round)).toEqual([1, 2])
    expect(byType.groups[0].calls.map((call) => call.id)).toEqual(['c2'])
    expect(byType.groups[1].calls.map((call) => call.id)).toEqual(['c4'])

    const bySummary = filterCalls(callVMs, { query: '支付' })
    expect(bySummary.matchedCount).toBe(1)
    expect(bySummary.groups).toHaveLength(1)
    expect(bySummary.groups[0].calls.map((call) => call.id)).toEqual(['c1'])

    const byId = filterCalls(callVMs, { query: 'C3' })
    expect(byId.matchedCount).toBe(1)
    expect(byId.groups[0].calls.map((call) => call.id)).toEqual(['c3'])

    const byName = filterCalls(callVMs, { query: '心跳' })
    expect(byName.matchedCount).toBe(1)
    expect(byName.groups[0].round).toBe(2)
    expect(byName.groups[0].calls.map((call) => call.id)).toEqual(['c5'])
  })

  it('关键词无匹配时返回空分组与 matchedCount = 0', () => {
    const callVMs = makeCallVMs()
    const result = filterCalls(callVMs, { query: 'not-exist' })
    expect(result).toEqual({ groups: [], matchedCount: 0, totalCount: 5 })
  })

  it('类型过滤仅保留合法枚举并去重，未知枚举值不参与过滤', () => {
    const callVMs = makeCallVMs()

    const tool = filterCalls(callVMs, { types: ['tool'] })
    expect(tool.matchedCount).toBe(1)
    expect(tool.groups.map((group) => group.round)).toEqual([1])
    expect(tool.groups[0].calls.map((call) => call.id)).toEqual(['c3'])
    expect(tool.groups[0].roundDurationMs).toBe(3500)

    const llm = filterCalls(callVMs, { types: ['llm', 'bogus', 'llm'] })
    expect(llm.matchedCount).toBe(2)
    expect(llm.groups.map((group) => group.calls.map((call) => call.id))).toEqual([['c2'], ['c4']])

    const unknownOnly = filterCalls(callVMs, { types: ['bogus'] })
    expect(unknownOnly.matchedCount).toBe(5)
    expect(unknownOnly.groups).toHaveLength(2)
  })

  it('状态过滤仅保留合法枚举并去重', () => {
    const callVMs = makeCallVMs()
    const result = filterCalls(callVMs, { statuses: ['error', 'running', 'nope', 'error'] })
    expect(result.matchedCount).toBe(2)
    expect(result.groups.map((group) => group.round)).toEqual([1, 2])
    expect(result.groups[0].calls.map((call) => call.id)).toEqual(['c3'])
    expect(result.groups[1].calls.map((call) => call.id)).toEqual(['c4'])

    const unknownOnly = filterCalls(callVMs, { statuses: ['nope'] })
    expect(unknownOnly.matchedCount).toBe(5)
  })

  it('关键词/类型/状态组合为 AND 条件', () => {
    const callVMs = makeCallVMs()
    const result = filterCalls(callVMs, {
      query: 'deepseek',
      types: ['llm'],
      statuses: ['running'],
    })
    expect(result.matchedCount).toBe(1)
    expect(result.totalCount).toBe(5)
    expect(result.groups).toHaveLength(1)
    expect(result.groups[0].round).toBe(2)
    expect(result.groups[0].calls.map((call) => call.id)).toEqual(['c4'])
    expect(result.groups[0].roundDurationMs).toBe(1500)
  })

  it('轮次耗时按过滤前该轮全部调用计算，过滤不改变轮次耗时', () => {
    const callVMs = makeCallVMs()
    const result = filterCalls(callVMs, { query: '支付' })
    expect(result.groups[0].roundDurationMs).toBe(3500)
    expect(result.groups[0].calls).toHaveLength(1)
  })

  it('轮次无有效时间时 roundDurationMs 为 0', () => {
    const callVMs = [
      vm({ id: 'x', round: 1, startAt: null, endAt: null, durationMs: null }),
      vm({ id: 'y', round: 2, startAt: 100, endAt: null, durationMs: null }),
    ]
    const result = filterCalls(callVMs)
    expect(result.groups[0]).toMatchObject({ round: 1, roundDurationMs: 0 })
    expect(result.groups[1]).toMatchObject({ round: 2, roundDurationMs: 0 })
  })

  it('输入乱序时分组按 round 升序且组内保持原顺序', () => {
    const callVMs = [
      vm({ id: 'r2-a', round: 2, startAt: 0, endAt: 100 }),
      vm({ id: 'r1-a', round: 1, startAt: 0, endAt: 100 }),
      vm({ id: 'r1-b', round: 1, startAt: 0, endAt: 100 }),
    ]
    const result = filterCalls(callVMs)
    expect(result.groups.map((group) => group.round)).toEqual([1, 2])
    expect(result.groups[0].calls.map((call) => call.id)).toEqual(['r1-a', 'r1-b'])
    expect(result.groups[1].calls.map((call) => call.id)).toEqual(['r2-a'])
  })

  it('不修改入参，非法输入返回安全默认', () => {
    const callVMs = makeCallVMs()
    const types = ['llm', 'llm']
    const statuses = ['success']
    const callsSnapshot = JSON.stringify(callVMs)
    const typesSnapshot = JSON.stringify(types)
    const statusesSnapshot = JSON.stringify(statuses)

    filterCalls(callVMs, { query: 'x', types, statuses })

    expect(JSON.stringify(callVMs)).toBe(callsSnapshot)
    expect(JSON.stringify(types)).toBe(typesSnapshot)
    expect(JSON.stringify(statuses)).toBe(statusesSnapshot)

    expect(filterCalls(null)).toEqual({ groups: [], matchedCount: 0, totalCount: 0 })
    expect(filterCalls(undefined, null)).toEqual({ groups: [], matchedCount: 0, totalCount: 0 })
  })
})
