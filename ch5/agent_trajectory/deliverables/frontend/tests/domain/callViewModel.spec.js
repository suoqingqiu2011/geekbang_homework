import { describe, expect, it } from 'vitest'
import { buildCallViewModels } from '../../src/domain/callViewModel.js'

const BASE = Date.parse('2026-12-15T09:30:00.000+08:00')
const iso = (offsetMs) => new Date(BASE + offsetMs).toISOString()

function makeFixture() {
  return {
    startTime: iso(0),
    endTime: iso(10000),
    calls: [
      {
        id: 'c1',
        parentId: null,
        round: 1,
        turn: 1,
        seq: 1,
        type: 'user',
        name: '用户输入',
        status: 'success',
        summary: '开始排查',
        startTime: iso(0),
        endTime: iso(1000),
        durationMs: 1000,
        preview: 'preview text',
        raw: { a: 1 },
      },
      {
        id: 'c2',
        parentId: null,
        round: 1,
        turn: 2,
        seq: 2,
        type: 'llm',
        name: 'deepseek-chat',
        status: 'success',
        summary: '分析',
        startTime: iso(1000),
        endTime: iso(3000),
        durationMs: 2001,
        tokenUsage: { input: 100, output: 50, total: 150 },
        timing: { timeToFirstTokenMs: 200, generationMs: 1800, throughputTokPerSec: 241.9 },
      },
      {
        id: 'c3',
        parentId: 'c2',
        round: 1,
        turn: 3,
        seq: 3,
        type: 'tool',
        name: 'read_file',
        status: 'error',
        summary: '读取失败',
        startTime: iso(3000),
        endTime: iso(3500),
        durationMs: 999,
        error: { code: 'TOOL_TIMEOUT', message: '工具超时', detail: '耗时过长' },
      },
      {
        id: 'c4',
        parentId: 'c3',
        round: 1,
        seq: 4,
        type: 'tool',
        name: 'grep',
        status: 'success',
        summary: '搜索',
        startTime: iso(4000),
        endTime: iso(4750),
      },
      {
        id: 'c5',
        parentId: null,
        round: 2,
        seq: 5,
        type: 'llm',
        name: 'deepseek-chat',
        status: 'running',
        summary: '生成中',
        startTime: iso(5000),
        durationMs: 1200,
      },
      {
        id: 'c6',
        parentId: null,
        round: 2,
        seq: 6,
        type: 'system',
        name: '心跳',
        status: 'success',
        summary: '',
        startTime: iso(6000),
        error: { code: '', message: '', detail: 123 },
      },
      {
        id: 'c7',
        parentId: 'ghost',
        round: 2,
        seq: 7,
        type: 'tool',
        name: 'late',
        status: 'success',
        summary: '孤立',
        startTime: iso(7000),
        endTime: iso(8000),
        durationMs: 1000,
        error: { message: 'oops' },
      },
    ],
  }
}

function byId(vms) {
  const map = {}
  for (const vm of vms) map[vm.id] = vm
  return map
}

describe('buildCallViewModels', () => {
  it('输出全部字段并遵循时长、比例、深度与归一化规则', () => {
    const session = makeFixture()
    const snapshot = JSON.stringify(session)
    const vms = buildCallViewModels(session)

    expect(vms.map((vm) => vm.id)).toEqual(['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7'])
    const map = byId(vms)

    expect(map.c1).toEqual({
      id: 'c1',
      parentId: null,
      childrenIds: [],
      round: 1,
      turn: 1,
      seq: 1,
      type: 'user',
      name: '用户输入',
      status: 'success',
      summary: '开始排查',
      startAt: BASE,
      endAt: BASE + 1000,
      durationMs: 1000,
      startOffsetMs: 0,
      offsetRatio: 0,
      widthRatio: 0.1,
      depth: 0,
      tokenTotal: null,
      hasError: false,
      error: null,
      preview: 'preview text',
      raw: { a: 1 },
      timing: null,
      tokenUsage: null,
    })

    expect(map.c2.parentId).toBeNull()
    expect(map.c2.childrenIds).toEqual(['c3'])
    expect(map.c2.startAt).toBe(BASE + 1000)
    expect(map.c2.endAt).toBe(BASE + 3000)
    expect(map.c2.durationMs).toBe(2001)
    expect(map.c2.startOffsetMs).toBe(1000)
    expect(map.c2.offsetRatio).toBeCloseTo(0.1, 10)
    expect(map.c2.widthRatio).toBeCloseTo(0.2001, 10)
    expect(map.c2.depth).toBe(0)
    expect(map.c2.tokenTotal).toBe(150)
    expect(map.c2.tokenUsage).toEqual({ input: 100, output: 50, total: 150 })
    expect(map.c2.timing).toEqual({
      timeToFirstTokenMs: 200,
      generationMs: 1800,
      throughputTokPerSec: 241.9,
    })
    expect(map.c2.hasError).toBe(false)
    expect(map.c2.error).toBeNull()
    expect(map.c2.preview).toBeNull()
    expect(map.c2.raw).toBeNull()

    expect(map.c3.parentId).toBe('c2')
    expect(map.c3.childrenIds).toEqual(['c4'])
    expect(map.c3.durationMs).toBe(500)
    expect(map.c3.offsetRatio).toBeCloseTo(0.3, 10)
    expect(map.c3.widthRatio).toBeCloseTo(0.05, 10)
    expect(map.c3.depth).toBe(1)
    expect(map.c3.hasError).toBe(true)
    expect(map.c3.error).toEqual({ code: 'TOOL_TIMEOUT', message: '工具超时', detail: '耗时过长' })
    expect(map.c3.turn).toBe(3)

    expect(map.c4.parentId).toBe('c3')
    expect(map.c4.childrenIds).toEqual([])
    expect(map.c4.durationMs).toBe(750)
    expect(map.c4.offsetRatio).toBeCloseTo(0.4, 10)
    expect(map.c4.widthRatio).toBeCloseTo(0.075, 10)
    expect(map.c4.depth).toBe(2)
    expect(map.c4.turn).toBeNull()
    expect(map.c4.hasError).toBe(false)

    expect(map.c5.parentId).toBeNull()
    expect(map.c5.endAt).toBeNull()
    expect(map.c5.durationMs).toBe(1200)
    expect(map.c5.offsetRatio).toBeCloseTo(0.5, 10)
    expect(map.c5.widthRatio).toBeCloseTo(0.12, 10)
    expect(map.c5.depth).toBe(0)

    expect(map.c6.endAt).toBeNull()
    expect(map.c6.durationMs).toBeNull()
    expect(map.c6.widthRatio).toBe(0)
    expect(map.c6.offsetRatio).toBeCloseTo(0.6, 10)
    expect(map.c6.hasError).toBe(true)
    expect(map.c6.error).toEqual({ code: '', message: '' })
    expect('detail' in map.c6.error).toBe(false)
    expect(map.c6.summary).toBe('')

    expect(map.c7.parentId).toBeNull()
    expect(map.c7.depth).toBe(0)
    expect(map.c7.hasError).toBe(true)
    expect(map.c7.error).toEqual({ code: '', message: 'oops' })
    expect('detail' in map.c7.error).toBe(false)

    expect(JSON.stringify(session)).toBe(snapshot)
  })

  it('比例夹紧到 [0, 1] 且 totalDurationMs <= 0 时比例为 0', () => {
    const session = {
      startTime: iso(0),
      endTime: iso(1000),
      calls: [
        { id: 'early', parentId: null, round: 1, seq: 1, type: 'user', name: 'n', status: 'success', summary: '', startTime: iso(-500), endTime: iso(-100), durationMs: 400 },
        { id: 'long', parentId: null, round: 1, seq: 2, type: 'llm', name: 'n', status: 'success', summary: '', startTime: iso(900), endTime: iso(2500), durationMs: 1600 },
        { id: 'after', parentId: null, round: 1, seq: 3, type: 'tool', name: 'n', status: 'success', summary: '', startTime: iso(2000), endTime: iso(2100), durationMs: 100 },
      ],
    }
    const map = byId(buildCallViewModels(session))
    expect(map.early.startOffsetMs).toBe(-500)
    expect(map.early.offsetRatio).toBe(0)
    expect(map.early.widthRatio).toBeCloseTo(0.4, 10)
    expect(map.long.offsetRatio).toBeCloseTo(0.9, 10)
    expect(map.long.widthRatio).toBe(1)
    expect(map.after.offsetRatio).toBe(1)
    expect(map.after.widthRatio).toBeCloseTo(0.1, 10)

    const zeroSession = {
      startTime: iso(0),
      endTime: iso(0),
      calls: [
        { id: 'z', parentId: null, round: 1, seq: 1, type: 'user', name: 'n', status: 'success', summary: '', startTime: iso(0), endTime: iso(0), durationMs: 0 },
      ],
    }
    const zeroVm = buildCallViewModels(zeroSession)[0]
    expect(zeroVm.durationMs).toBe(0)
    expect(zeroVm.startOffsetMs).toBe(0)
    expect(zeroVm.offsetRatio).toBe(0)
    expect(zeroVm.widthRatio).toBe(0)
  })

  it('会话起止时间无效时总时长回退为调用时间跨度', () => {
    const session = {
      startTime: iso(0),
      endTime: 'invalid',
      calls: [
        { id: 'a', parentId: null, round: 1, seq: 1, type: 'user', name: 'n', status: 'success', summary: '', startTime: iso(0), endTime: iso(3000), durationMs: 3000 },
        { id: 'b', parentId: null, round: 1, seq: 2, type: 'llm', name: 'n', status: 'success', summary: '', startTime: iso(1000), endTime: iso(2000), durationMs: 1000 },
      ],
    }
    const map = byId(buildCallViewModels(session))
    expect(map.a.offsetRatio).toBe(0)
    expect(map.a.widthRatio).toBe(1)
    expect(map.b.startOffsetMs).toBe(1000)
    expect(map.b.offsetRatio).toBeCloseTo(1 / 3, 10)
    expect(map.b.widthRatio).toBeCloseTo(1 / 3, 10)

    const noSessionStart = {
      startTime: 'invalid',
      endTime: 'invalid',
      calls: [
        { id: 'a', parentId: null, round: 1, seq: 1, type: 'user', name: 'n', status: 'success', summary: '', startTime: iso(0), endTime: iso(2000), durationMs: 2000 },
        { id: 'b', parentId: null, round: 1, seq: 2, type: 'llm', name: 'n', status: 'success', summary: '', startTime: iso(1000), endTime: iso(3000), durationMs: 2000 },
      ],
    }
    const noStartMap = byId(buildCallViewModels(noSessionStart))
    expect(noStartMap.a.startOffsetMs).toBe(0)
    expect(noStartMap.a.offsetRatio).toBe(0)
    expect(noStartMap.a.widthRatio).toBeCloseTo(2 / 3, 10)
    expect(noStartMap.b.widthRatio).toBeCloseTo(2 / 3, 10)
  })

  it('按 round↑ → startAt↑（null 排后）→ seq↑ → id 字典序排序并保留并行调用', () => {
    const session = {
      startTime: iso(0),
      endTime: iso(10000),
      calls: [
        { id: 'b', parentId: null, round: 1, seq: 2, startTime: iso(1000), endTime: iso(3000), durationMs: 2000 },
        { id: 'a', parentId: null, round: 1, seq: 2, startTime: iso(1000), endTime: iso(3000), durationMs: 2000 },
        { id: 'n', parentId: null, round: 1, seq: 1, startTime: 'invalid' },
        { id: 'm', parentId: null, round: 1, seq: 3, startTime: 'invalid' },
        { id: 'r2', parentId: null, round: 2, seq: 1, startTime: iso(0) },
      ],
    }
    const vms = buildCallViewModels(session)
    expect(vms.map((vm) => vm.id)).toEqual(['a', 'b', 'n', 'm', 'r2'])
    expect(vms[0].startAt).toBe(BASE + 1000)
    expect(vms[0].endAt).toBe(BASE + 3000)
    expect(vms[2].startAt).toBeNull()
    expect(vms[2].endAt).toBeNull()
    expect(vms[2].durationMs).toBeNull()
  })

  it('缺失可选字段归一化为 null 且不抛异常', () => {
    const session = {
      startTime: iso(0),
      endTime: iso(1000),
      calls: [
        {
          id: 'only-required',
          parentId: null,
          round: 1,
          seq: 1,
          type: 'system',
          name: 'event',
          status: 'success',
          summary: '摘要',
          startTime: iso(0),
        },
      ],
    }
    const vm = buildCallViewModels(session)[0]
    expect(vm.turn).toBeNull()
    expect(vm.endAt).toBeNull()
    expect(vm.durationMs).toBeNull()
    expect(vm.tokenTotal).toBeNull()
    expect(vm.hasError).toBe(false)
    expect(vm.error).toBeNull()
    expect(vm.preview).toBeNull()
    expect(vm.raw).toBeNull()
    expect(vm.timing).toBeNull()
    expect(vm.tokenUsage).toBeNull()
    expect(vm.childrenIds).toEqual([])
    expect(vm.depth).toBe(0)
  })

  it('session 为 null/非法或 calls 非法时返回空数组', () => {
    expect(buildCallViewModels(null)).toEqual([])
    expect(buildCallViewModels(undefined)).toEqual([])
    expect(buildCallViewModels({})).toEqual([])
    expect(buildCallViewModels({ calls: 'bad' })).toEqual([])
    expect(buildCallViewModels({ calls: [null, 'x', 1] })).toEqual([])
  })

  it('parentId 非法降级与 buildCallTree 一致，深度由合法父链计算', () => {
    const session = {
      startTime: iso(0),
      endTime: iso(10000),
      calls: [
        { id: 'root', parentId: null, round: 1, seq: 1, type: 'user', name: 'n', status: 'success', summary: '', startTime: iso(0) },
        { id: 'child', parentId: 'root', round: 1, seq: 2, type: 'llm', name: 'n', status: 'success', summary: '', startTime: iso(1000) },
        { id: 'grand', parentId: 'child', round: 1, seq: 3, type: 'tool', name: 'n', status: 'success', summary: '', startTime: iso(2000) },
        { id: 'self', parentId: 'self', round: 1, seq: 4, type: 'tool', name: 'n', status: 'success', summary: '', startTime: iso(3000) },
        { id: 'late-parent', parentId: 'grand', round: 1, seq: 5, type: 'tool', name: 'n', status: 'success', summary: '', startTime: iso(1500) },
        { id: 'orphan', parentId: 'ghost', round: 1, seq: 6, type: 'tool', name: 'n', status: 'success', summary: '', startTime: iso(4000) },
      ],
    }
    const map = byId(buildCallViewModels(session))
    expect(map.root.parentId).toBeNull()
    expect(map.root.depth).toBe(0)
    expect(map.root.childrenIds).toEqual(['child'])
    expect(map.child.parentId).toBe('root')
    expect(map.child.depth).toBe(1)
    expect(map.child.childrenIds).toEqual(['grand'])
    expect(map.grand.parentId).toBe('child')
    expect(map.grand.depth).toBe(2)
    expect(map.self.parentId).toBeNull()
    expect(map.self.depth).toBe(0)
    expect(map['late-parent'].parentId).toBeNull()
    expect(map['late-parent'].depth).toBe(0)
    expect(map.orphan.parentId).toBeNull()
    expect(map.orphan.depth).toBe(0)
  })
})
