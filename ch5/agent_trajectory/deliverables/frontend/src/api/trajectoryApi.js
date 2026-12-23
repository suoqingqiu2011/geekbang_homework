/**
 * 轨迹数据集相关接口封装。
 * 依据：design/05-frontend-design.md §5.1.2、04-api-design.md §4-§6。
 * 所有失败均抛出 http.js 归一化错误对象 { status, code, message, details }。
 */
import { request } from './http.js'

/**
 * 获取合并后的轨迹数据集。
 * @returns {Promise<Object>} Dataset（含派生字段 session.source）
 */
export function fetchDataset() {
  return request('/dataset', { method: 'GET', timeoutMs: 15000 })
}

/**
 * 导入数据集 JSON。
 * @param {Object} dataset 原始 Dataset JSON（workspaces + sessions）
 * @returns {Promise<{ importId: string, importedCount: number, importedSessionIds: string[], importedWorkspaceIds: string[] }>}
 */
export function importDataset(dataset) {
  return request('/sessions/import', { method: 'POST', body: dataset, timeoutMs: 30000 })
}

/**
 * 一键转换 DeepSeek Harness 会话日志（.zip / .jsonl / .jsonl.zstd）为 schema v1.0 数据集并导入。
 * @param {File | Blob} file 日志文件（以原始字节上传）
 * @returns {Promise<{ importId: string, importedCount: number, importedSessionIds: string[], importedWorkspaceIds: string[], dataset: Object }>}
 */
export function convertSessionLog(file) {
  const name = file && typeof file.name === 'string' ? file.name : ''
  return request(`/sessions/convert?filename=${encodeURIComponent(name)}`, {
    method: 'POST',
    body: file,
    timeoutMs: 120000,
  })
}

/**
 * 删除导入会话。
 * @param {string} sessionId 会话 id
 * @returns {Promise<{ deleted: boolean, sessionId: string }>}
 */
export function deleteSession(sessionId) {
  return request(`/sessions/${encodeURIComponent(sessionId)}`, { method: 'DELETE' })
}
