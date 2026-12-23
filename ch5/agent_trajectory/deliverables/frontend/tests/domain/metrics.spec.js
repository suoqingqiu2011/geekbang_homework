import { describe, expect, it } from 'vitest'
import { computeSessionSummary } from '../../src/domain/metrics.js'

describe('computeSessionSummary', () => {
  it('计算总时长、轮次、调用数、状态/类型计数与 Token 合计', () => {
    const session = {
      startTime: '2026-12-15T09:30:00.000+08:00',
      endTime: '2026-12-15T09:31:52.900+08:00',
      totalDurationMs: 1,
      rounds: [{ round: 1 }, { round: 2 }],
      calls: [
        { id: 'c1', round: 1, type: 'user', status: 'success', tokenUsage: { total: 100 } },
        { id: 'c2', round: 1, type: 'llm', status: 'error', tokenUsage: { total: 50.5 } },
        { id: 'c3', round: 2, type: 'tool', status: 'cancelled', tokenUsage: { total: -5 } },
        { id: 'c4', round: 2, type: 'llm', status: 'running', tokenUsage: { total: Number.NaN } },
        { id: 'c5', round: 2, type: 'system', status: 'success' },
        { id: 'c6', round: 2, type: 'unknown', status: 'unknown', tokenUsage: { total: 'abc' } },
      ],
    }
    const snapshot = JSON.stringify(session)

    expect(computeSessionSummary(session)).toEqual({
      totalDurationMs: 112900,
      roundCount: 2,
      callCount: 6,
      statusCounts: { success: 2, error: 1, cancelled: 1, running: 1 },
      typeCounts: { user: 1, llm: 2, tool: 1, system: 1 },
      tokenTotal: 150.5,
    })
    expect(JSON.stringify(session)).toBe(snapshot)
  })

  it('roundCount 按调用 round 去重计算（跳号按实际去重数量）', () => {
    const session = {
      startTime: '2026-12-15T09:30:00.000+08:00',
      endTime: '2026-12-15T09:30:10.000+08:00',
      rounds: [{ round: 1 }, { round: 2 }, { round: 3 }, { round: 4 }],
      calls: [
        { round: 1, type: 'user', status: 'success' },
        { round: 1, type: 'llm', status: 'success' },
        { round: 3, type: 'tool', status: 'success' },
      ],
    }
    const summary = computeSessionSummary(session)
    expect(summary.roundCount).toBe(2)
    expect(summary.callCount).toBe(3)
    expect(summary.typeCounts).toEqual({ user: 1, llm: 1, tool: 1, system: 0 })
  })

  it('会话起止时间无效时回退为调用最早开始到最晚结束的跨度并向下取整', () => {
    const session = {
      startTime: 'invalid',
      endTime: 'invalid',
      calls: [
        {
          round: 1,
          type: 'user',
          status: 'success',
          startTime: '2026-12-15T09:30:00.000+08:00',
          endTime: '2026-12-15T09:30:01.000+08:00',
        },
        {
          round: 1,
          type: 'llm',
          status: 'success',
          startTime: '2026-12-15T09:30:00.250+08:00',
          endTime: '2026-12-15T09:30:03.500+08:00',
        },
        {
          round: 1,
          type: 'tool',
          status: 'success',
          startTime: 'invalid',
          endTime: 'invalid',
        },
      ],
    }
    expect(computeSessionSummary(session).totalDurationMs).toBe(3500)
  })

  it('会话 endTime 早于 startTime 时回退为调用时间跨度', () => {
    const session = {
      startTime: '2026-12-15T09:31:00.000+08:00',
      endTime: '2026-12-15T09:30:00.000+08:00',
      calls: [
        {
          round: 1,
          type: 'user',
          status: 'success',
          startTime: '2026-12-15T09:30:00.000+08:00',
          endTime: '2026-12-15T09:30:01.000+08:00',
        },
      ],
    }
    expect(computeSessionSummary(session).totalDurationMs).toBe(1000)
  })

  it('会话与调用均无有效时间时总时长为 0', () => {
    const session = {
      startTime: 'invalid',
      endTime: 'invalid',
      calls: [{ round: 1, type: 'user', status: 'success', startTime: 'invalid' }],
    }
    expect(computeSessionSummary(session).totalDurationMs).toBe(0)
  })

  it('calls 缺失或非数组时按 0 调用处理', () => {
    const summary = computeSessionSummary({
      startTime: '2026-12-15T09:30:00.000+08:00',
      endTime: '2026-12-15T09:30:02.000+08:00',
    })
    expect(summary).toEqual({
      totalDurationMs: 2000,
      roundCount: 0,
      callCount: 0,
      statusCounts: { success: 0, error: 0, cancelled: 0, running: 0 },
      typeCounts: { user: 0, llm: 0, tool: 0, system: 0 },
      tokenTotal: 0,
    })
    expect(computeSessionSummary({ calls: 'bad' }).callCount).toBe(0)
  })

  it('session 为 null/非对象时返回全 0 安全默认对象', () => {
    const empty = {
      totalDurationMs: 0,
      roundCount: 0,
      callCount: 0,
      statusCounts: { success: 0, error: 0, cancelled: 0, running: 0 },
      typeCounts: { user: 0, llm: 0, tool: 0, system: 0 },
      tokenTotal: 0,
    }
    expect(computeSessionSummary(null)).toEqual(empty)
    expect(computeSessionSummary(undefined)).toEqual(empty)
    expect(computeSessionSummary('bad')).toEqual(empty)
    expect(computeSessionSummary([])).toEqual(empty)
    expect(computeSessionSummary(42)).toEqual(empty)
  })
})
