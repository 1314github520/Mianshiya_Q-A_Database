import type {
  ChatRequest,
  Conversation,
  ConversationDetail,
  Model,
  RecommendResponse,
  RegenerateRequest,
} from '../types'
import type { SSEHandlers } from './sse'
import { http } from './http'
import { streamSSE } from './sse'

/** 接口路径集中管理,便于后端路由变更时统一修改 */
const ENDPOINTS = {
  conversations: '/conversations',
  conversation: (id: string) => `/conversations/${id}`,
  models: '/models',
  chatStream: '/chat/stream',
  chatRegenerate: '/chat/regenerate',
  chatRecommend: '/chat/recommend',
} as const

/**
 * 真实接口层,对接 FastAPI 后端(经 vite proxy 转发)
 * 注意:http 响应拦截器已统一解包 data,因此调用方无需再 .data
 */
export const realApi = {
  /** 会话列表 */
  listConversations: async (): Promise<Conversation[]> =>
    http.get<Conversation[]>(ENDPOINTS.conversations),

  /** 新建会话 */
  createConversation: async (title?: string): Promise<Conversation> =>
    http.post<Conversation>(ENDPOINTS.conversations, { title }),

  /** 会话详情(含消息) */
  getConversation: async (id: string): Promise<ConversationDetail> =>
    http.get<ConversationDetail>(ENDPOINTS.conversation(id)),

  /** 更新会话(重命名/置顶) */
  updateConversation: async (
    id: string,
    data: { title?: string; pinned?: boolean },
  ): Promise<Conversation> => http.put<Conversation>(ENDPOINTS.conversation(id), data),

  /** 删除会话(无返回体) */
  deleteConversation: async (id: string): Promise<void> => {
    await http.delete(ENDPOINTS.conversation(id))
  },

  /** 可用模型列表 */
  listModels: async (): Promise<Model[]> => http.get<Model[]>(ENDPOINTS.models),

  /** 流式对话(SSE) */
  streamChat: (
    req: ChatRequest,
    handlers: SSEHandlers,
    signal?: AbortSignal,
  ): Promise<void> => streamSSE(ENDPOINTS.chatStream, req, handlers, signal),

  /** 流式重新生成(SSE) */
  regenerate: (
    req: RegenerateRequest,
    handlers: SSEHandlers,
    signal?: AbortSignal,
  ): Promise<void> => streamSSE(ENDPOINTS.chatRegenerate, req, handlers, signal),

  /** 推荐相似题目(基于用户提供的 query 检索向量库) */
  recommendQuestions: async (conversation_id: string, query: string): Promise<RecommendResponse> =>
    http.post<RecommendResponse>(ENDPOINTS.chatRecommend, { conversation_id, query }),
}
