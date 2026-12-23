import { describe, expect, it } from 'vitest'
import {
  formatDuration,
  formatTimestamp,
  formatOffset,
  formatToken,
  formatThroughput,
  formatRelativeTime,
} from '../../src/domain/format.js'

describe('formatDuration', () => {
  it('按规则格式化毫秒、秒与分钟级别时长', () => {
    expect(formatDuration(0)).toBe('0 ms')
    expect(formatDuration(420)).toBe('420 ms')
    expect(formatDuration(999)).toBe('999 ms')
    expect(formatDuration(1000)).toBe('1.00 秒')
    expect(formatDuration(3400)).toBe('3.40 秒')
    expect(formatDuration(59999)).toBe('60.00 秒')
    expect(formatDuration(60000)).toBe('1 分 00 秒')
    expect(formatDuration(80000)).toBe('1 分 20 秒')
    expect(formatDuration(125000)).toBe('2 分 05 秒')
    expect(formatDuration(3600000)).toBe('60 分 00 秒')
  })

  it('负值按 0 处理', () => {
    expect(formatDuration(-1)).toBe('0 ms')
    expect(formatDuration(-1500)).toBe('0 ms')
  })

  it('空值与无效数值返回占位符', () => {
    expect(formatDuration(null)).toBe('—')
    expect(formatDuration(undefined)).toBe('—')
    expect(formatDuration(Number.NaN)).toBe('—')
    expect(formatDuration(Number.POSITIVE_INFINITY)).toBe('—')
    expect(formatDuration('420')).toBe('—')
  })
})

describe('formatTimestamp', () => {
  it('按本地时区输出 YYYY-MM-DD HH:mm:ss.SSS 并补零', () => {
    const ts = new Date(2026, 0, 2, 3, 4, 5, 6).getTime()
    expect(formatTimestamp(ts)).toBe('2026-01-02 03:04:05.006')
    expect(formatTimestamp(new Date(ts).toISOString())).toBe('2026-01-02 03:04:05.006')

    const ts2 = new Date(2026, 11, 31, 23, 59, 58, 999).getTime()
    expect(formatTimestamp(ts2)).toBe('2026-12-31 23:59:58.999')
  })

  it('支持 ISO 字符串输入', () => {
    const ts = Date.parse('2026-10-07T00:05:27.707+08:00')
    const local = new Date(ts)
    const pad = (value, length = 2) => String(value).padStart(length, '0')
    const expected = `${local.getFullYear()}-${pad(local.getMonth() + 1)}-${pad(local.getDate())} ${pad(local.getHours())}:${pad(local.getMinutes())}:${pad(local.getSeconds())}.${pad(local.getMilliseconds(), 3)}`
    expect(formatTimestamp('2026-10-07T00:05:27.707+08:00')).toBe(expected)
    expect(formatTimestamp('2026-10-07T00:05:27.707+08:00')).toBe(formatTimestamp(ts))
  })

  it('空值与无效输入返回占位符', () => {
    expect(formatTimestamp(null)).toBe('—')
    expect(formatTimestamp(undefined)).toBe('—')
    expect(formatTimestamp('')).toBe('—')
    expect(formatTimestamp('   ')).toBe('—')
    expect(formatTimestamp('not-a-date')).toBe('—')
    expect(formatTimestamp(Number.NaN)).toBe('—')
    expect(formatTimestamp(Number.POSITIVE_INFINITY)).toBe('—')
  })
})

describe('formatOffset', () => {
  it('格式化正负偏移为 ±mm:ss.SSS', () => {
    expect(formatOffset(0)).toBe('+00:00.000')
    expect(formatOffset(3400)).toBe('+00:03.400')
    expect(formatOffset(80050)).toBe('+01:20.050')
    expect(formatOffset(-3400)).toBe('-00:03.400')
    expect(formatOffset(-80050)).toBe('-01:20.050')
    expect(formatOffset(3600000)).toBe('+60:00.000')
  })

  it('空值与无效输入返回占位符', () => {
    expect(formatOffset(null)).toBe('—')
    expect(formatOffset(undefined)).toBe('—')
    expect(formatOffset(Number.NaN)).toBe('—')
    expect(formatOffset(Number.POSITIVE_INFINITY)).toBe('—')
    expect(formatOffset('100')).toBe('—')
  })
})

describe('formatToken', () => {
  it('格式化为 N tok 并四舍五入', () => {
    expect(formatToken(455)).toBe('455 tok')
    expect(formatToken(0)).toBe('0 tok')
    expect(formatToken(455.6)).toBe('456 tok')
  })

  it('空值与无效输入返回占位符', () => {
    expect(formatToken(null)).toBe('—')
    expect(formatToken(undefined)).toBe('—')
    expect(formatToken(Number.NaN)).toBe('—')
    expect(formatToken(Number.POSITIVE_INFINITY)).toBe('—')
    expect(formatToken('455')).toBe('—')
  })
})

describe('formatThroughput', () => {
  it('格式化为 X.X tok/s', () => {
    expect(formatThroughput(241.9)).toBe('241.9 tok/s')
    expect(formatThroughput(0)).toBe('0.0 tok/s')
    expect(formatThroughput(12.34)).toBe('12.3 tok/s')
  })

  it('空值与无效输入返回占位符', () => {
    expect(formatThroughput(null)).toBe('—')
    expect(formatThroughput(undefined)).toBe('—')
    expect(formatThroughput(Number.NaN)).toBe('—')
    expect(formatThroughput(Number.NEGATIVE_INFINITY)).toBe('—')
    expect(formatThroughput('1')).toBe('—')
  })
})

describe('formatRelativeTime', () => {
  const base = Date.parse('2026-10-07T12:00:00.000+08:00')

  it('按差值区间输出刚刚/N 分钟前/N 小时前/N 天前', () => {
    expect(formatRelativeTime(base, base)).toBe('刚刚')
    expect(formatRelativeTime(base + 30000, base)).toBe('刚刚')
    expect(formatRelativeTime(base - 59999, base)).toBe('刚刚')
    expect(formatRelativeTime(base - 60000, base)).toBe('1 分钟前')
    expect(formatRelativeTime(base - 3 * 60000, base)).toBe('3 分钟前')
    expect(formatRelativeTime(base - 59 * 60000, base)).toBe('59 分钟前')
    expect(formatRelativeTime(base - 3600000, base)).toBe('1 小时前')
    expect(formatRelativeTime(base - 2 * 3600000 - 5 * 60000, base)).toBe('2 小时前')
    expect(formatRelativeTime(base - 86400000, base)).toBe('1 天前')
    expect(formatRelativeTime(base - 5 * 86400000, base)).toBe('5 天前')
    expect(formatRelativeTime(base - 29 * 86400000, base)).toBe('29 天前')
  })

  it('超过等于 30 天输出本地日期 YYYY-MM-DD', () => {
    const oldTs = new Date(2026, 8, 1, 10, 30, 0).getTime()
    const now = oldTs + 30 * 86400000
    expect(formatRelativeTime(oldTs, now)).toBe('2026-09-01')
    expect(formatRelativeTime(new Date(oldTs).toISOString(), now)).toBe('2026-09-01')
  })

  it('未传入 now 时默认使用当前时间', () => {
    expect(formatRelativeTime(Date.now())).toBe('刚刚')
  })

  it('无效输入返回占位符', () => {
    expect(formatRelativeTime(null, base)).toBe('—')
    expect(formatRelativeTime(undefined, base)).toBe('—')
    expect(formatRelativeTime('', base)).toBe('—')
    expect(formatRelativeTime('bad-date', base)).toBe('—')
    expect(formatRelativeTime(Number.NaN, base)).toBe('—')
  })
})
