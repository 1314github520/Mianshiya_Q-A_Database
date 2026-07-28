/**
 * 练习评估 API service
 * 封装 POST /practice/start 与 submit/result 端点
 * (http.ts 已配置 baseURL='/api',因此这里只写相对路径)
 *
 * 注意:http 响应拦截器已统一解包 data,因此调用方无需再 .data
 */
import http from './http'
import type {
  PracticeSessionListResponse,
  PracticeSessionResult,
  PracticeStartPayload,
  PracticeStartResponse,
  PracticeSubmitPayload,
  PracticeSubmitResponse,
  PracticeSummaryPayload,
  PracticeSummaryResponse,
} from '../types'

/** 接口路径集中管理(不带 /api 前缀,由 http.ts 的 baseURL 统一拼上) */
const ENDPOINTS = {
  start: '/practice/start',
  sessions: '/practice/sessions',
  session: (id: string) => `/practice/${id}`,
  submit: (id: string) => `/practice/${id}/submit`,
  result: (id: string) => `/practice/${id}/result`,
  summary: (id: string) => `/practice/${id}/summary`,
  discard: (id: string) => `/practice/${id}`,
} as const

/** 开始一次练习:从指定文档随机抽题 */
export function startPractice(
  payload: PracticeStartPayload,
): Promise<PracticeStartResponse> {
  return http.post<PracticeStartResponse>(ENDPOINTS.start, payload)
}

/** 提交单题答案并触发 LLM 评估 */
export function submitAnswer(
  sessionId: string,
  payload: PracticeSubmitPayload,
): Promise<PracticeSubmitResponse> {
  return http.post<PracticeSubmitResponse>(ENDPOINTS.submit(sessionId), payload)
}

/** 获取会话详情(刷新页面后恢复状态) */
export function getPracticeSession(
  sessionId: string,
): Promise<PracticeStartResponse> {
  return http.get<PracticeStartResponse>(ENDPOINTS.session(sessionId))
}

/** 获取会话最终结果(含平均分) */
export function getPracticeResult(
  sessionId: string,
): Promise<PracticeSessionResult> {
  return http.get<PracticeSessionResult>(ENDPOINTS.result(sessionId))
}

/** 列出指定文档的历史练习会话(按时间倒序) */
export function listPracticeSessions(
  documentId: string,
): Promise<PracticeSessionListResponse> {
  return http.get<PracticeSessionListResponse>(ENDPOINTS.sessions, {
    params: { document_id: documentId },
  })
}

/** 作废一次练习:删除会话及全部题目记录(用户主动放弃时调用) */
export function discardPracticeSession(
  sessionId: string,
): Promise<{ session_id: string; discarded: boolean }> {
  return http.delete<{ session_id: string; discarded: boolean }>(
    ENDPOINTS.discard(sessionId),
  )
}

/** 生成/获取练习整体评语(命中缓存时 cached=true,不消耗 LLM 配额) */
export function generatePracticeSummary(
  sessionId: string,
  payload: PracticeSummaryPayload,
): Promise<PracticeSummaryResponse> {
  return http.post<PracticeSummaryResponse>(
    ENDPOINTS.summary(sessionId),
    payload,
  )
}
