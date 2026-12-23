import { describe, expect, it } from 'vitest'
import { loadTrajectory, validateTrajectory } from '../../src/domain/validation.js'

const ISO = (seconds, ms = 0) =>
  `2026-12-15T09:30:${String(seconds).padStart(2, '0')}.${String(ms).padStart(3, '0')}+08:00`

function makeCall(overrides = {}) {
  return {
    id: 'c1',
    parentId: null,
    round: 1,
    seq: 1,
    type: 'user',
    name: '用户输入',
    status: 'success',
    summary: '用户输入内容',
    startTime: ISO(0),
    endTime: ISO(0, 200),
    durationMs: 200,
    ...overrides,
  }
}

function makeSession(overrides = {}) {
  return {
    id: 'sess-1',
    workspaceId: 'ws-1',
    title: '示例会话',
    agent: 'agent-a',
    model: 'model-a',
    status: 'success',
    startTime: ISO(0),
    endTime: ISO(10),
    totalDurationMs: 10000,
    rounds: [{ round: 1, title: '第一轮' }],
    calls: [
      makeCall(),
      makeCall({
        id: 'c2',
        parentId: 'c1',
        round: 1,
        seq: 2,
        type: 'llm',
        name: 'model-a',
        summary: '分析',
        startTime: ISO(0, 500),
        endTime: ISO(2),
        durationMs: 1500,
        tokenUsage: { input: 100, output: 100, total: 200 },
      }),
    ],
    ...overrides,
  }
}

function makeDataset(overrides = {}) {
  return {
    schemaVersion: '1.0',
    generatedAt: '2026-12-15T11:05:00.000+08:00',
    workspaces: [{ id: 'ws-1', name: '工作区一' }],
    sessions: [makeSession()],
    ...overrides,
  }
}

function hasPath(issues, path) {
  return issues.some((issue) => issue.path === path)
}

function issueAt(issues, path) {
  return issues.find((issue) => issue.path === path)
}

describe('validateTrajectory', () => {
  it('合法数据集校验通过且无告警', () => {
    const result = validateTrajectory(makeDataset())
    expect(result).toEqual({ valid: true, errors: [], warnings: [] })
  })

  it('允许未知附加字段与 session.source', () => {
    const dataset = makeDataset({
      extraTop: 'ok',
      workspaces: [{ id: 'ws-1', name: '工作区一', extra: true }],
      sessions: [makeSession({ source: 'sample', extraSession: 1 })],
    })
    dataset.sessions[0].calls[0].extraCall = { anything: true }
    expect(validateTrajectory(dataset)).toEqual({ valid: true, errors: [], warnings: [] })

    const imported = makeDataset({ sessions: [makeSession({ source: 'imported' })] })
    expect(validateTrajectory(imported)).toEqual({ valid: true, errors: [], warnings: [] })
  })

  it('顶层非对象返回 $ 错误', () => {
    for (const raw of [null, undefined, [], 'str', 42]) {
      const result = validateTrajectory(raw)
      expect(result.valid).toBe(false)
      expect(result.errors).toEqual([{ path: '$', message: expect.any(String) }])
      expect(result.warnings).toEqual([])
    }
  })

  it('顶层字段校验：schemaVersion / generatedAt / workspaces / sessions', () => {
    const result = validateTrajectory(
      makeDataset({
        schemaVersion: '2.0',
        generatedAt: 'not-a-date',
        workspaces: [],
        sessions: 'bad',
      }),
    )
    expect(result.valid).toBe(false)
    expect(hasPath(result.errors, 'schemaVersion')).toBe(true)
    expect(hasPath(result.errors, 'generatedAt')).toBe(true)
    expect(hasPath(result.errors, 'workspaces')).toBe(true)
    expect(hasPath(result.errors, 'sessions')).toBe(true)

    const missing = validateTrajectory({})
    expect(hasPath(missing.errors, 'schemaVersion')).toBe(true)
    expect(hasPath(missing.errors, 'generatedAt')).toBe(true)
    expect(hasPath(missing.errors, 'workspaces')).toBe(true)
    expect(hasPath(missing.errors, 'sessions')).toBe(true)

    const badTime = validateTrajectory(makeDataset({ generatedAt: '2026-12-15T11:05:00' }))
    expect(hasPath(badTime.errors, 'generatedAt')).toBe(true)

    const badWorkspaces = validateTrajectory(makeDataset({ workspaces: 'bad' }))
    expect(hasPath(badWorkspaces.errors, 'workspaces')).toBe(true)
  })

  it('Workspace 必填与 id 唯一校验', () => {
    const result = validateTrajectory(
      makeDataset({
        workspaces: [
          { id: 'ws-1', name: '工作区一' },
          { id: 'ws-1', name: '' },
          { id: '', name: '缺 id' },
          'bad',
        ],
      }),
    )
    expect(result.valid).toBe(false)
    expect(hasPath(result.errors, 'workspaces[1].id')).toBe(true)
    expect(hasPath(result.errors, 'workspaces[1].name')).toBe(true)
    expect(hasPath(result.errors, 'workspaces[2].id')).toBe(true)
    expect(hasPath(result.errors, 'workspaces[3]')).toBe(true)
  })

  it('Session 必填、枚举、时间与引用校验', () => {
    const result = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            id: '',
            workspaceId: 'ws-missing',
            title: '',
            agent: '',
            model: '',
            status: 'error',
            startTime: 'bad',
            endTime: 'bad',
            totalDurationMs: -1,
            rounds: 'bad',
            calls: 'bad',
          }),
          makeSession({ id: 'sess-2', status: 'failed', startTime: ISO(10), endTime: ISO(5) }),
          makeSession({ id: 'sess-2' }),
        ],
      }),
    )
    expect(result.valid).toBe(false)
    const prefix = 'sessions[0]'
    expect(hasPath(result.errors, `${prefix}.id`)).toBe(true)
    expect(hasPath(result.errors, `${prefix}.workspaceId`)).toBe(true)
    expect(hasPath(result.errors, `${prefix}.title`)).toBe(true)
    expect(hasPath(result.errors, `${prefix}.agent`)).toBe(true)
    expect(hasPath(result.errors, `${prefix}.model`)).toBe(true)
    expect(hasPath(result.errors, `${prefix}.status`)).toBe(true)
    expect(hasPath(result.errors, `${prefix}.startTime`)).toBe(true)
    expect(hasPath(result.errors, `${prefix}.endTime`)).toBe(true)
    expect(hasPath(result.errors, `${prefix}.totalDurationMs`)).toBe(true)
    expect(hasPath(result.errors, `${prefix}.rounds`)).toBe(true)
    expect(hasPath(result.errors, `${prefix}.calls`)).toBe(true)
    expect(hasPath(result.errors, 'sessions[1].endTime')).toBe(true)
    expect(hasPath(result.errors, 'sessions[2].id')).toBe(true)
  })

  it('Session rounds 项校验与 workspaceId 引用缺失', () => {
    const result = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            workspaceId: 'ws-unknown',
            rounds: [{ round: 0 }, { round: 1.5 }, 'bad', { round: 1 }],
          }),
        ],
      }),
    )
    expect(result.valid).toBe(false)
    expect(hasPath(result.errors, 'sessions[0].workspaceId')).toBe(true)
    expect(hasPath(result.errors, 'sessions[0].rounds[0].round')).toBe(true)
    expect(hasPath(result.errors, 'sessions[0].rounds[1].round')).toBe(true)
    expect(hasPath(result.errors, 'sessions[0].rounds[2]')).toBe(true)
  })

  it('Call 必填字段、枚举、唯一性与可选字段类型校验', () => {
    const badCall = makeCall({
      id: '',
      parentId: 123,
      round: 0,
      seq: 0,
      type: 'bad',
      status: 'bad',
      name: '',
      summary: 123,
      startTime: 'bad',
      turn: 0,
      endTime: 'bad',
      durationMs: -1,
      tokenUsage: { input: -1, total: -1 },
      timing: { timeToFirstTokenMs: -1, generationMs: 'x' },
      preview: 123,
      raw: 123,
    })
    const errorCall = makeCall({
      id: 'c-err',
      parentId: null,
      round: 1,
      seq: 3,
      status: 'error',
    })
    const result = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            calls: [badCall, makeCall({ id: 'c-dup', seq: 1 }), makeCall({ id: 'c-dup', seq: 1 }), errorCall],
          }),
        ],
      }),
    )
    expect(result.valid).toBe(false)
    const p = 'sessions[0].calls[0]'
    expect(hasPath(result.errors, `${p}.id`)).toBe(true)
    expect(hasPath(result.errors, `${p}.parentId`)).toBe(true)
    expect(hasPath(result.errors, `${p}.round`)).toBe(true)
    expect(hasPath(result.errors, `${p}.seq`)).toBe(true)
    expect(hasPath(result.errors, `${p}.type`)).toBe(true)
    expect(hasPath(result.errors, `${p}.status`)).toBe(true)
    expect(hasPath(result.errors, `${p}.name`)).toBe(true)
    expect(hasPath(result.errors, `${p}.summary`)).toBe(true)
    expect(hasPath(result.errors, `${p}.startTime`)).toBe(true)
    expect(hasPath(result.errors, `${p}.turn`)).toBe(true)
    expect(hasPath(result.errors, `${p}.endTime`)).toBe(true)
    expect(hasPath(result.errors, `${p}.durationMs`)).toBe(true)
    expect(hasPath(result.errors, `${p}.tokenUsage.input`)).toBe(true)
    expect(hasPath(result.errors, `${p}.tokenUsage.total`)).toBe(true)
    expect(hasPath(result.errors, `${p}.timing.timeToFirstTokenMs`)).toBe(true)
    expect(hasPath(result.errors, `${p}.timing.generationMs`)).toBe(true)
    expect(hasPath(result.errors, `${p}.preview`)).toBe(true)
    expect(hasPath(result.errors, `${p}.raw`)).toBe(true)

    expect(hasPath(result.errors, 'sessions[0].calls[2].id')).toBe(true)
    expect(hasPath(result.errors, 'sessions[0].calls[2].seq')).toBe(true)
    expect(hasPath(result.errors, 'sessions[0].calls[3].error')).toBe(true)
  })

  it('Call 必填 parentId 缺失与 error 字段结构校验', () => {
    const missingParent = makeCall({ id: 'c1' })
    delete missingParent.parentId
    const result = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            calls: [
              missingParent,
              makeCall({
                id: 'c2',
                seq: 2,
                status: 'error',
                startTime: ISO(1),
                endTime: ISO(2),
                durationMs: 1000,
                error: { code: '', message: '', detail: 123 },
              }),
            ],
          }),
        ],
      }),
    )
    expect(result.valid).toBe(false)
    expect(hasPath(result.errors, 'sessions[0].calls[0].parentId')).toBe(true)
    expect(hasPath(result.errors, 'sessions[0].calls[1].error.code')).toBe(true)
    expect(hasPath(result.errors, 'sessions[0].calls[1].error.message')).toBe(true)
    expect(hasPath(result.errors, 'sessions[0].calls[1].error.detail')).toBe(true)
  })

  it('Call 对象非法与 endTime 早于 startTime、tokenUsage/timing 非对象校验', () => {
    const result = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            calls: [
              'bad',
              makeCall({
                id: 'c2',
                seq: 2,
                startTime: ISO(2),
                endTime: ISO(1),
                durationMs: 1000,
                tokenUsage: 'bad',
                timing: 'bad',
              }),
            ],
          }),
        ],
      }),
    )
    expect(result.valid).toBe(false)
    expect(hasPath(result.errors, 'sessions[0].calls[0]')).toBe(true)
    expect(hasPath(result.errors, 'sessions[0].calls[1].endTime')).toBe(true)
    expect(hasPath(result.errors, 'sessions[0].calls[1].tokenUsage')).toBe(true)
    expect(hasPath(result.errors, 'sessions[0].calls[1].timing')).toBe(true)
  })

  it('告警：summary 超过 200 字符或包含换行', () => {
    const result = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            calls: [
              makeCall({ summary: 'a'.repeat(201) }),
              makeCall({
                id: 'c2',
                seq: 2,
                startTime: ISO(1),
                endTime: ISO(2),
                durationMs: 1000,
                summary: '第一行\n第二行',
              }),
            ],
          }),
        ],
      }),
    )
    expect(result.valid).toBe(true)
    expect(result.errors).toEqual([])
    expect(hasPath(result.warnings, 'sessions[0].calls[0].summary')).toBe(true)
    expect(hasPath(result.warnings, 'sessions[0].calls[1].summary')).toBe(true)
    expect(issueAt(result.warnings, 'sessions[0].calls[0].summary').message).toContain('200')
    expect(issueAt(result.warnings, 'sessions[0].calls[1].summary').message).toContain('换行')
  })

  it('告警：round 跳号未从 1 连续递增', () => {
    const result = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            rounds: [{ round: 1 }, { round: 3 }],
            calls: [
              makeCall({ id: 'c1', round: 1, seq: 1 }),
              makeCall({
                id: 'c2',
                round: 3,
                seq: 2,
                startTime: ISO(1),
                endTime: ISO(2),
                durationMs: 1000,
              }),
            ],
          }),
        ],
      }),
    )
    expect(result.valid).toBe(true)
    expect(hasPath(result.warnings, 'sessions[0].calls[1].round')).toBe(true)
    expect(issueAt(result.warnings, 'sessions[0].calls[1].round').message).toContain('缺少第 2 轮')
  })

  it('告警：调用 startTime 落在会话时间范围之外', () => {
    const before = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            calls: [
              makeCall({
                startTime: '2026-12-15T09:29:59.000+08:00',
                endTime: '2026-12-15T09:30:00.000+08:00',
                durationMs: 1000,
              }),
            ],
            rounds: [{ round: 1 }],
          }),
        ],
      }),
    )
    expect(before.valid).toBe(true)
    expect(hasPath(before.warnings, 'sessions[0].calls[0].startTime')).toBe(true)

    const after = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            calls: [
              makeCall({
                startTime: '2026-12-15T09:30:11.000+08:00',
                endTime: '2026-12-15T09:30:12.000+08:00',
                durationMs: 1000,
              }),
            ],
            rounds: [{ round: 1 }],
          }),
        ],
      }),
    )
    expect(after.valid).toBe(true)
    expect(hasPath(after.warnings, 'sessions[0].calls[0].startTime')).toBe(true)
  })

  it('告警：durationMs 与 endTime - startTime 差值 > 1ms 才告警', () => {
    const inconsistent = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            calls: [
              makeCall({
                startTime: ISO(0),
                endTime: ISO(1),
                durationMs: 1005,
              }),
            ],
            rounds: [{ round: 1 }],
          }),
        ],
      }),
    )
    expect(inconsistent.valid).toBe(true)
    expect(hasPath(inconsistent.warnings, 'sessions[0].calls[0].durationMs')).toBe(true)
    expect(issueAt(inconsistent.warnings, 'sessions[0].calls[0].durationMs').message).toContain('5')

    const tolerated = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            calls: [
              makeCall({
                startTime: ISO(0),
                endTime: ISO(1),
                durationMs: 1001,
              }),
            ],
            rounds: [{ round: 1 }],
          }),
        ],
      }),
    )
    expect(tolerated.valid).toBe(true)
    expect(tolerated.warnings).toEqual([])
  })

  it('告警：rounds[].round 与调用实际轮次不匹配（双向）', () => {
    const extraRound = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            rounds: [{ round: 1 }, { round: 2 }],
          }),
        ],
      }),
    )
    expect(extraRound.valid).toBe(true)
    expect(hasPath(extraRound.warnings, 'sessions[0].rounds[1].round')).toBe(true)

    const missingRound = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            rounds: [{ round: 1 }],
            calls: [
              makeCall(),
              makeCall({
                id: 'c2',
                round: 2,
                seq: 2,
                startTime: ISO(1),
                endTime: ISO(2),
                durationMs: 1000,
              }),
            ],
          }),
        ],
      }),
    )
    expect(missingRound.valid).toBe(true)
    expect(hasPath(missingRound.warnings, 'sessions[0].rounds')).toBe(true)
    expect(issueAt(missingRound.warnings, 'sessions[0].rounds').message).toContain('第 2 轮')
  })

  it('告警：parentId 不存在/自引用/父晚于子/父等于子时降级并告警', () => {
    const cases = [
      { parentId: 'ghost' },
      { parentId: 'c1' },
      { parentId: 'c2', startTime: ISO(5), endTime: ISO(6), durationMs: 1000, otherStart: ISO(6) },
    ]
    for (const item of cases) {
      const calls = [
        makeCall({
          id: 'c1',
          parentId: item.parentId,
          seq: 1,
          startTime: item.startTime ?? ISO(0),
          endTime: item.endTime ?? ISO(0, 200),
          durationMs: item.durationMs ?? 200,
        }),
      ]
      if (item.parentId === 'c2') {
        calls.push(
          makeCall({
            id: 'c2',
            parentId: null,
            seq: 2,
            startTime: item.otherStart,
            endTime: ISO(7),
            durationMs: 1000,
          }),
        )
      }
      const result = validateTrajectory(
        makeDataset({ sessions: [makeSession({ calls, rounds: [{ round: 1 }] })] }),
      )
      expect(result.valid).toBe(true)
      expect(result.errors).toEqual([])
      expect(hasPath(result.warnings, 'sessions[0].calls[0].parentId')).toBe(true)
    }

    const equalStart = validateTrajectory(
      makeDataset({
        sessions: [
          makeSession({
            calls: [
              makeCall({ id: 'c1', parentId: 'c2', seq: 1 }),
              makeCall({
                id: 'c2',
                parentId: null,
                seq: 2,
                startTime: ISO(0),
                endTime: ISO(0, 200),
                durationMs: 200,
              }),
            ],
            rounds: [{ round: 1 }],
          }),
        ],
      }),
    )
    expect(equalStart.valid).toBe(true)
    expect(hasPath(equalStart.warnings, 'sessions[0].calls[0].parentId')).toBe(true)
  })

  it('errors 非空时 warnings 仍完整返回', () => {
    const result = validateTrajectory(
      makeDataset({
        generatedAt: 'bad',
        sessions: [
          makeSession({
            calls: [
              makeCall({ summary: 'a'.repeat(201), parentId: 'ghost' }),
              makeCall({
                id: 'c2',
                parentId: null,
                seq: 2,
                startTime: ISO(1),
                endTime: ISO(2),
                durationMs: 1000,
              }),
            ],
          }),
        ],
      }),
    )
    expect(result.valid).toBe(false)
    expect(hasPath(result.errors, 'generatedAt')).toBe(true)
    expect(hasPath(result.warnings, 'sessions[0].calls[0].summary')).toBe(true)
    expect(hasPath(result.warnings, 'sessions[0].calls[0].parentId')).toBe(true)
  })
})

describe('loadTrajectory', () => {
  it('校验失败时返回 dataset null、空摘要、errors 与完整 warnings', () => {
    const raw = makeDataset({
      generatedAt: 'bad',
      sessions: [
        makeSession({
          calls: [makeCall({ summary: 'a'.repeat(201) }), makeCall({ id: 'c2', seq: 2, startTime: ISO(1), endTime: ISO(2), durationMs: 1000 })],
          rounds: [{ round: 1 }],
        }),
      ],
    })
    const result = loadTrajectory(raw)
    expect(result.dataset).toBeNull()
    expect(result.summaryBySession).toEqual({})
    expect(hasPath(result.errors, 'generatedAt')).toBe(true)
    expect(hasPath(result.warnings, 'sessions[0].calls[0].summary')).toBe(true)
  })

  it('校验通过时返回深拷贝数据集与会话摘要', () => {
    const raw = makeDataset({
      extraTop: { nested: [1, 2] },
      sessions: [
        makeSession({
          source: 'sample',
          calls: [
            makeCall({ tokenUsage: { total: 100 } }),
            makeCall({
              id: 'c2',
              parentId: 'c1',
              seq: 2,
              type: 'llm',
              startTime: ISO(0, 500),
              endTime: ISO(2),
              durationMs: 1500,
              tokenUsage: { total: 200 },
            }),
          ],
          rounds: [{ round: 1 }],
        }),
      ],
    })
    const snapshot = JSON.stringify(raw)
    const result = loadTrajectory(raw)

    expect(result.errors).toEqual([])
    expect(result.warnings).toEqual([])
    expect(result.dataset).toEqual(raw)
    expect(result.dataset).not.toBe(raw)
    expect(result.dataset.sessions[0]).not.toBe(raw.sessions[0])
    expect(result.dataset.sessions[0].calls[0]).not.toBe(raw.sessions[0].calls[0])
    expect(result.summaryBySession['sess-1']).toEqual({
      totalDurationMs: 10000,
      roundCount: 1,
      callCount: 2,
      statusCounts: { success: 2, error: 0, cancelled: 0, running: 0 },
      typeCounts: { user: 1, llm: 1, tool: 0, system: 0 },
      tokenTotal: 300,
    })
    expect(JSON.stringify(raw)).toBe(snapshot)

    // 修改返回的数据集不影响入参
    result.dataset.sessions[0].title = '被修改'
    expect(raw.sessions[0].title).toBe('示例会话')
  })

  it('保留告警且不改写原始 parentId，缺失可选字段保持缺失', () => {
    const raw = makeDataset({
      sessions: [
        makeSession({
          calls: [
            makeCall({ parentId: 'ghost' }),
            makeCall({ id: 'c2', parentId: null, seq: 2, startTime: ISO(1), endTime: ISO(2), durationMs: 1000 }),
          ],
          rounds: [{ round: 1 }],
        }),
      ],
    })
    const result = loadTrajectory(raw)
    expect(result.errors).toEqual([])
    expect(hasPath(result.warnings, 'sessions[0].calls[0].parentId')).toBe(true)
    expect(result.dataset.sessions[0].calls[0].parentId).toBe('ghost')
    expect('preview' in result.dataset.sessions[0].calls[0]).toBe(false)
    expect('raw' in result.dataset.sessions[0].calls[0]).toBe(false)
    expect('timing' in result.dataset.sessions[0].calls[0]).toBe(false)
    expect(result.summaryBySession['sess-1'].callCount).toBe(2)
    expect(result.summaryBySession['sess-1'].totalDurationMs).toBe(10000)
  })
})
