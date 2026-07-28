/** 会话角色类型 */
export type Role = 'user' | 'assistant' | 'system'

/** 会话列表项(对应 GET /api/conversations 响应元素) */
export interface Conversation {
  id: string
  title: string
  created_at: string
  updated_at: string
  /** 是否置顶 */
  pinned?: boolean
}

/** 单条消息 */
export interface Message {
  id: string
  role: Role
  content: string
  created_at: string
  /** 是否正在流式生成中(仅 assistant 消息使用) */
  streaming?: boolean
  /** 本次回复中使用的工具列表(仅 assistant 消息使用,由 SSE tool_use 事件收集) */
  tool_usages?: ToolUsage[]
  /** 本次回复引用的来源列表(仅 assistant 消息使用,由 SSE source 事件收集) */
  sources?: Source[]
  /** 推荐题目列表(由"推荐题目"按钮触发,不持久化到 DB,仅前端状态) */
  recommended_questions?: RecommendQuestion[]
  /** 是否正在加载推荐题目 */
  loading_recommend?: boolean
}

/** 工具使用记录(由 SSE tool_use 事件收集) */
export interface ToolUsage {
  /** 工具名称(如 "tavily_search") */
  tool_name: string
  /** 搜索到的网页数(非搜索工具为 0) */
  page_count: number
  /** 搜索结果列表(仅搜索类工具有值,点击胶囊后展开显示) */
  results?: ToolResult[]
}

/** 搜索结果项(标题 + 网址) */
export interface ToolResult {
  /** 网页标题 */
  title: string
  /** 网页网址 */
  url: string
}

/** 会话详情(含消息列表,对应 GET /api/conversations/{id}) */
export interface ConversationDetail extends Conversation {
  messages: Message[]
}

/** 可用模型(对应 GET /api/models) */
export interface Model {
  id: string
  name: string
}

/** 流式对话请求体(对应 POST /api/chat/stream) */
export interface ChatRequest {
  conversation_id?: string
  message: string
  model: string
  thinking: boolean
}

/** 重新生成请求体(对应 POST /api/chat/regenerate) */
export interface RegenerateRequest {
  conversation_id: string
  model: string
  thinking: boolean
}

// ===== 文档管理相关类型 =====

/** 文档状态 */
export type DocumentStatus = 'pending' | 'processing' | 'ready' | 'failed'

/** 检索方法 */
export type RetrievalMethod = 'dense' | 'sparse' | 'hybrid'

/** 文档信息(对应 GET /api/documents 响应元素) */
export interface Document {
  id: string
  filename: string
  original_name: string
  size: number
  file_type: string
  status: DocumentStatus
  chunk_count: number
  created_at: string
  updated_at: string
}

/** 文档上传响应(对应 POST /api/documents/upload) */
export interface DocumentUploadResponse {
  id: string
  filename: string
  size: number
  status: DocumentStatus
  chunk_count: number
  created_at: string
}

/** 文档重新索引响应(对应 POST /api/documents/{id}/reindex) */
export interface DocumentReindexResponse {
  id: string
  status: DocumentStatus
}

/** 文档切块(对应 GET /api/documents/{id}/chunks 响应项)
 * 题库场景下每块对应一道题,question/answer 为结构化字段,
 * content 为原始切块文本(格式为 "Q: {question}\nA: {answer}")
 */
export interface Chunk {
  id: string
  document_id: string
  content: string
  question: string
  answer: string
  /** 页码(纯文本文件无页码,为 null) */
  page: number | null
  /** 切块序号(从 0 起,按题目在文件中出现顺序编号) */
  chunk_index: number
  created_at: string
}

/** 引用来源(对应 AGENTS.md 6.9 引用来源数据结构,由 SSE source 事件收集) */
export interface Source {
  /** 文档 ID */
  doc_id: string
  /** 文档名称 */
  doc_name: string
  /** 页码(PDF) */
  page: number
  /** 原文片段 */
  chunk_text: string
  /** 重排序后的最终分数 */
  score: number
  /** 召回来源 */
  retrieval_method: RetrievalMethod
}

/** 推荐题目(对应 POST /api/chat/recommend 响应项) */
export interface RecommendQuestion {
  /** 文档 ID */
  doc_id: string
  /** 文档名称 */
  doc_name: string
  /** 题目 */
  question: string
  /** 参考答案 */
  answer: string
  /** 原文片段 */
  chunk_text: string
  /** 相似度分数 */
  score: number
  /** 召回来源 */
  retrieval_method: RetrievalMethod
}

/** 推荐题目响应(对应 POST /api/chat/recommend) */
export interface RecommendResponse {
  questions: RecommendQuestion[]
}

// ===== 练习评估相关类型 =====

/** 练习题目(对应后端 PracticeQuestionOut) */
export interface PracticeQuestion {
  id: string
  session_id: string
  chunk_id: string
  question: string
  reference_answer: string
  /** 用户答案,评估前为 null */
  user_answer: string | null
  /** LLM 评分(0-100),评估前为 null */
  score: number | null
  /** LLM 评语,评估前为 null */
  feedback: string | null
  question_index: number
  created_at: string
  /** 评估完成时间,评估前为 null */
  completed_at: string | null
}

/** 开始练习请求体(对应后端 PracticeStartIn) */
export interface PracticeStartPayload {
  document_id: string
  /** 抽题数量 1-10,默认 10 */
  question_count: number
  /** 评估用的 LLM 模型 id(与对话模型一致) */
  model: string
  thinking: boolean
}

/** 开始练习响应(对应后端 PracticeStartOut) */
export interface PracticeStartResponse {
  session_id: string
  document_id: string
  document_name: string
  total_questions: number
  questions: PracticeQuestion[]
}

/** 提交单题答案请求(对应后端 PracticeSubmitIn) */
export interface PracticeSubmitPayload {
  question_id: string
  user_answer: string
  model: string
  thinking: boolean
}

/** 提交答案响应(对应后端 PracticeSubmitOut) */
export interface PracticeSubmitResponse {
  question_id: string
  score: number
  feedback: string
  completed_at: string
}

/** 会话最终结果(对应后端 PracticeSessionResultOut) */
export interface PracticeSessionResult {
  session_id: string
  document_id: string
  document_name: string
  total_questions: number
  completed_count: number
  /** 平均分,完成 0 题时为 null */
  average_score: number | null
  created_at: string
  completed_at: string | null
  /** LLM 生成的整体评语,未生成时为 null */
  summary: string | null
  questions: PracticeQuestion[]
}

/** 历史练习列表项(对应后端 PracticeSessionListItem) */
export interface PracticeSessionListItem {
  session_id: string
  document_id: string
  document_name: string
  total_questions: number
  completed_count: number
  average_score: number | null
  created_at: string
  completed_at: string | null
  /** 是否已生成整体评语(避免重复触发总结接口) */
  has_summary: boolean
}

/** 历史练习列表响应(对应后端 PracticeSessionListOut) */
export interface PracticeSessionListResponse {
  document_id: string
  sessions: PracticeSessionListItem[]
}

/** 生成整体评语 - 请求体(对应后端 PracticeSummaryIn) */
export interface PracticeSummaryPayload {
  model: string
  thinking: boolean
}

/** 生成整体评语 - 响应(对应后端 PracticeSummaryOut) */
export interface PracticeSummaryResponse {
  session_id: string
  summary: string
  /** true 表示服务端已有缓存(直接返回),false 表示本次新生成 */
  cached: boolean
}
