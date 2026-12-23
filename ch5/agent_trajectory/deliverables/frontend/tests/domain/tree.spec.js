import { describe, expect, it } from 'vitest'
import { buildCallTree } from '../../src/domain/tree.js'

const T = (seconds) => `2026-12-15T09:30:${String(seconds).padStart(2, '0')}.000+08:00`

describe('buildCallTree', () => {
  it('构建父子关系并按 WP-002 排序 roots 与 children', () => {
    const session = {
      calls: [
        { id: 'a', parentId: null, round: 1, seq: 1, startTime: T(0) },
        { id: 'c', parentId: 'b', round: 1, seq: 3, startTime: T(3) },
        { id: 'b', parentId: 'a', round: 1, seq: 2, startTime: T(1) },
        { id: 'd', parentId: 'a', round: 1, seq: 4, startTime: T(2) },
        { id: 'e', parentId: null, round: 2, seq: 5, startTime: T(0) },
      ],
    }
    const snapshot = JSON.stringify(session)
    expect(buildCallTree(session)).toEqual({
      roots: ['a', 'e'],
      childrenByParent: {
        a: ['b', 'd'],
        b: ['c'],
      },
    })
    expect(JSON.stringify(session)).toBe(snapshot)
  })

  it('并行调用（时间重叠）各自保留并按 startTime/seq/id 稳定排序', () => {
    const session = {
      calls: [
        { id: 'p1', parentId: 'root', round: 1, seq: 2, startTime: T(2) },
        { id: 'p3', parentId: 'root', round: 1, seq: 5, startTime: T(1) },
        { id: 'p2', parentId: 'root', round: 1, seq: 3, startTime: T(2) },
        { id: 'root', parentId: null, round: 1, seq: 1, startTime: T(0) },
      ],
    }
    expect(buildCallTree(session)).toEqual({
      roots: ['root'],
      childrenByParent: {
        root: ['p3', 'p1', 'p2'],
      },
    })
  })

  it('同 startTime 同 seq 时按 id 字典序排序', () => {
    const session = {
      calls: [
        { id: 'z', parentId: null, round: 1, seq: 1, startTime: T(0) },
        { id: 'a', parentId: null, round: 1, seq: 1, startTime: T(0) },
        { id: 'm', parentId: null, round: 1, seq: 1, startTime: T(0) },
      ],
    }
    expect(buildCallTree(session).roots).toEqual(['a', 'm', 'z'])
  })

  it('startTime 无效（null）的调用排在同轮有效时间之后并按其 seq 参与比较', () => {
    const session = {
      calls: [
        { id: 'null-seq3', parentId: null, round: 1, seq: 3, startTime: 'invalid' },
        { id: 'valid', parentId: null, round: 1, seq: 5, startTime: T(1) },
        { id: 'null-seq1', parentId: null, round: 1, seq: 1, startTime: 'invalid' },
      ],
    }
    expect(buildCallTree(session).roots).toEqual(['valid', 'null-seq1', 'null-seq3'])
  })

  it('parentId 指向不存在调用时降级为根', () => {
    const session = {
      calls: [
        { id: 'a', parentId: null, round: 1, seq: 1, startTime: T(0) },
        { id: 'b', parentId: 'ghost', round: 1, seq: 2, startTime: T(1) },
      ],
    }
    expect(buildCallTree(session)).toEqual({
      roots: ['a', 'b'],
      childrenByParent: {},
    })
  })

  it('parentId 自引用时降级为根', () => {
    const session = {
      calls: [{ id: 'a', parentId: 'a', round: 1, seq: 1, startTime: T(0) }],
    }
    expect(buildCallTree(session)).toEqual({ roots: ['a'], childrenByParent: {} })
  })

  it('父调用 startTime 晚于或等于子调用时降级为根', () => {
    const laterParent = {
      calls: [
        { id: 'child', parentId: 'parent', round: 1, seq: 1, startTime: T(5) },
        { id: 'parent', parentId: null, round: 1, seq: 2, startTime: T(6) },
      ],
    }
    expect(buildCallTree(laterParent)).toEqual({
      roots: ['child', 'parent'],
      childrenByParent: {},
    })

    const equalStart = {
      calls: [
        { id: 'child', parentId: 'parent', round: 1, seq: 1, startTime: T(5) },
        { id: 'parent', parentId: null, round: 1, seq: 2, startTime: T(5) },
      ],
    }
    expect(buildCallTree(equalStart)).toEqual({
      roots: ['child', 'parent'],
      childrenByParent: {},
    })
  })

  it('父调用在数组中后出现但开始更早时仍识别为合法父子', () => {
    const session = {
      calls: [
        { id: 'child', parentId: 'parent', round: 1, seq: 2, startTime: T(2) },
        { id: 'parent', parentId: null, round: 1, seq: 1, startTime: T(1) },
      ],
    }
    expect(buildCallTree(session)).toEqual({
      roots: ['parent'],
      childrenByParent: { parent: ['child'] },
    })
  })

  it('空会话或非法 calls 返回空树', () => {
    expect(buildCallTree(null)).toEqual({ roots: [], childrenByParent: {} })
    expect(buildCallTree({})).toEqual({ roots: [], childrenByParent: {} })
    expect(buildCallTree({ calls: 'bad' })).toEqual({ roots: [], childrenByParent: {} })
    expect(buildCallTree({ calls: [] })).toEqual({ roots: [], childrenByParent: {} })
  })

  it('childrenByParent 仅包含存在子调用的父', () => {
    const session = {
      calls: [
        { id: 'a', parentId: null, round: 1, seq: 1, startTime: T(0) },
        { id: 'b', parentId: 'a', round: 1, seq: 2, startTime: T(1) },
        { id: 'c', parentId: null, round: 1, seq: 3, startTime: T(2) },
      ],
    }
    const tree = buildCallTree(session)
    expect(Object.keys(tree.childrenByParent)).toEqual(['a'])
    expect(tree.roots).toEqual(['a', 'c'])
  })
})
