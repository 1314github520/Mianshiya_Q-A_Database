import { defineStore } from 'pinia'
import { ref, watch } from 'vue'
import type {
  ChatRequest,
  Conversation,
  Message,
  Model,
  RegenerateRequest,
  Source,
  ToolUsage,
} from '../types'
import { chatApi } from '../services'
import type { SSEHandlers } from '../services/sse'
import { genId } from '../utils/id'
import { formatErrorMessage } from '../config'

// ===== localStorage 持久化 key =====
// 用户偏好(模型选择、思考开关)持久化,刷新页面不丢失
const LS_KEY_MODEL = 'chat.currentModel'
const LS_KEY_THINKING = 'chat.thinking'

/** 安全读取 localStorage 字符串 */
function lsGet(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

/** 安全写入 localStorage */
function lsSet(key: string, value: string): void {
  try {
    localStorage.setItem(key, value)
  } catch {
    // 隐私模式或配额耗尽,忽略
  }
}

/**
 * 聊天状态管理 store
 * 管理会话列表、当前会话消息、模型选择、深度思考开关等
 * 支持流式发送 / 停止 / 重新生成
 *
 * 错误处理策略:
 * - store.error 暴露给 UI 层(全局 toast 监听),不再 console.warn 静默吞
 * - 关键 action 失败后阻断后续流程(如 currentModel 为空时不允许 sendMessage)
 */
export const useChatStore = defineStore('chat', () => {
  // ===== state =====
  /** 会话列表 */
  const conversations = ref<Conversation[]>([])
  /** 当前会话 id */
  const currentConversationId = ref<string | null>(null)
  /** 当前会话的消息列表 */
  const messages = ref<Message[]>([])
  /** 可用模型列表 */
  const models = ref<Model[]>([])
  /** 当前选中的模型 id(从 localStorage 恢复) */
  const currentModel = ref<string>(lsGet(LS_KEY_MODEL) ?? '')
  /** 深度思考开关(从 localStorage 恢复) */
  const thinking = ref<boolean>(lsGet(LS_KEY_THINKING) === 'true')
  /** 是否正在生成回复 */
  const isSending = ref<boolean>(false)
  /** 全局错误信息(由 App 层 GlobalToast 监听) */
  const error = ref<string | null>(null)

  // 模块级 AbortController,用于中断正在进行的流式请求
  let abortController: AbortController | null = null

  // ===== 用户偏好持久化 =====
  watch(currentModel, (v) => {
    if (v) lsSet(LS_KEY_MODEL, v)
  })
  watch(thinking, (v) => {
    lsSet(LS_KEY_THINKING, String(v))
  })

  // ===== actions =====
  /** 清除当前 error(供 UI 层 toast 关闭时调用) */
  function clearError(): void {
    error.value = null
  }

  /**
   * 从后端加载可用模型列表,并设置默认 currentModel
   * 失败时暴露 error,UI 层可见可重试
   */
  async function initModels(): Promise<void> {
    try {
      models.value = await chatApi.listModels()
    } catch (err) {
      error.value = `加载模型列表失败: ${err instanceof Error ? err.message : '未知错误'}`
      return
    }
    if (!currentModel.value && models.value.length > 0) {
      currentModel.value = models.value[0].id
    }
  }

  /**
   * 新建会话(调用后端接口持久化),插入列表开头并切换为当前会话
   * 失败时暴露 error,并阻止后续 sendMessage 流程(返回 null 让调用方判断)
   */
  async function newConversation(): Promise<void> {
    try {
      const conv = await chatApi.createConversation()
      conversations.value.unshift(conv)
      currentConversationId.value = conv.id
      messages.value = []
    } catch (err) {
      error.value = `新建会话失败: ${err instanceof Error ? err.message : '未知错误'}`
    }
  }

  // 会话切换请求序号:用于消除快速切换会话时的竞态条件
  // 每次切换 ++seq,异步加载完成后比对 seq,若非最新请求则丢弃结果
  let switchSeq = 0

  /**
   * 切换当前会话,并加载该会话的历史消息
   * 加载失败时暴露 error,而非静默置空
   *
   * 竞态保护:快速切换会话时,旧请求的响应可能在新请求之后返回,
   * 此时旧响应会被丢弃(比对 switchSeq),避免界面显示错误会话的消息。
   */
  async function switchConversation(id: string): Promise<void> {
    const seq = ++switchSeq
    currentConversationId.value = id
    try {
      const detail = await chatApi.getConversation(id)
      // 比对序号:若切换过程中又切换了其他会话,丢弃本次结果
      if (seq !== switchSeq) return
      messages.value = detail.messages
    } catch (err) {
      if (seq !== switchSeq) return
      messages.value = []
      error.value = `加载会话消息失败: ${err instanceof Error ? err.message : '未知错误'}`
    }
  }

  /**
   * 删除指定会话(调用后端接口 + 更新本地 state)
   * 若删除的是当前会话,则切换到列表第一项,或清空当前会话
   */
  async function deleteConversation(id: string): Promise<void> {
    try {
      await chatApi.deleteConversation(id)
    } catch (err) {
      error.value = `删除会话失败: ${err instanceof Error ? err.message : '未知错误'}`
      return
    }
    const idx = conversations.value.findIndex((c) => c.id === id)
    if (idx === -1) return
    conversations.value.splice(idx, 1)
    if (currentConversationId.value === id) {
      const next = conversations.value[0]
      if (next) {
        await switchConversation(next.id)
      } else {
        currentConversationId.value = null
        messages.value = []
      }
    }
  }

  /**
   * 重命名会话标题(调用后端接口持久化)
   */
  async function renameConversation(id: string, newTitle: string): Promise<void> {
    try {
      const updated = await chatApi.updateConversation(id, { title: newTitle })
      const conv = conversations.value.find((c) => c.id === id)
      if (conv) {
        conv.title = updated.title
        conv.updated_at = updated.updated_at
      }
    } catch (err) {
      error.value = `重命名会话失败: ${err instanceof Error ? err.message : '未知错误'}`
    }
  }

  /**
   * 置顶/取消置顶会话(调用后端接口持久化)
   * 后端已按 pinned DESC, updated_at DESC 排序,前端无需手动排序
   */
  async function togglePinConversation(id: string): Promise<void> {
    const conv = conversations.value.find((c) => c.id === id)
    if (!conv) return
    const newPinned = !conv.pinned
    try {
      await chatApi.updateConversation(id, { pinned: newPinned })
      conv.pinned = newPinned
      // 重新加载会话列表以获取后端排序结果
      await loadConversations()
    } catch (err) {
      error.value = `置顶操作失败: ${err instanceof Error ? err.message : '未知错误'}`
    }
  }

  /**
   * 设置当前模型
   */
  function setModel(id: string): void {
    currentModel.value = id
  }

  /**
   * 切换深度思考开关
   * 不传参则取反;传参则直接设置
   */
  function toggleThinking(value?: boolean): void {
    thinking.value = value ?? !thinking.value
  }

  /**
   * 向当前消息列表追加一条 user 消息
   */
  function addUserMessage(content: string): void {
    messages.value.push({
      id: genId(),
      role: 'user',
      content,
      created_at: new Date().toISOString(),
    })
  }

  /**
   * 向当前消息列表追加一条 streaming=true 的 assistant 占位消息
   * @returns 占位消息的响应式代理对象,供 SSE handlers 直接修改字段
   *
   * 重要:必须返回响应式代理,而非原始 msg 对象。
   * Vue 3 的 ref<T[]> 在 push 普通对象时,会在访问时通过 toReactive() 返回代理,
   * 但 push 后的 msg 变量仍是原始对象。若返回原始对象,SSE handlers 修改
   * placeholder.content 时不会触发模板更新(表现为流式内容不实时显示,
   * 只有刷新或切换页面才显示)。
   * 通过数组索引访问得到的是代理对象,修改代理才会触发响应式更新。
   */
  function addAssistantPlaceholder(): Message {
    const msg: Message = {
      id: genId(),
      role: 'assistant',
      content: '',
      created_at: new Date().toISOString(),
      streaming: true,
    }
    messages.value.push(msg)
    // 返回响应式代理对象(从数组索引取回),而非原始 msg
    return messages.value[messages.value.length - 1]
  }

  /**
   * 设置是否正在生成回复
   */
  function setSending(value: boolean): void {
    isSending.value = value
  }

  /**
   * 加载会话列表;若列表非空且当前无选中会话,自动切换到第一项
   */
  async function loadConversations(): Promise<void> {
    try {
      const list = await chatApi.listConversations()
      conversations.value = list
      if (list.length > 0 && !currentConversationId.value) {
        await switchConversation(list[0].id)
      }
    } catch (err) {
      conversations.value = []
      error.value = `加载会话列表失败: ${err instanceof Error ? err.message : '未知错误'}`
    }
  }

  /**
   * 构建 SSE 事件回调集合(sendMessage / regenerate 共用)
   * 直接持有 placeholder 消息引用,O(1) 更新内容,避免每次 onDelta 都 find
   */
  function buildSSEHandlers(placeholder: Message): SSEHandlers {
    return {
      onDelta: (c) => {
        placeholder.content += c
      },
      onToolUse: (usage: ToolUsage) => {
        if (!placeholder.tool_usages) placeholder.tool_usages = []
        placeholder.tool_usages.push(usage)
      },
      onSource: (sources: Source[]) => {
        placeholder.sources = sources
      },
      onDone: (d) => {
        if (d.conversation_id && !currentConversationId.value) {
          currentConversationId.value = d.conversation_id
        }
        placeholder.streaming = false
      },
      onError: (msg) => {
        placeholder.content += formatErrorMessage(msg)
        placeholder.streaming = false
      },
      onAbort: () => {
        // 用户主动中断:保留已生成内容,仅结束 streaming 状态
        placeholder.streaming = false
      },
    }
  }

  /**
   * 发送一条用户消息并流式接收 assistant 回复
   */
  async function sendMessage(content: string): Promise<void> {
    if (isSending.value || !content) return
    // 模型未加载完成时阻断,避免发送空 model 导致后端 422
    if (!currentModel.value) {
      error.value = '模型未就绪,请稍后重试或刷新页面'
      return
    }
    if (currentConversationId.value === null) {
      await newConversation()
      // 新建失败则阻断
      if (currentConversationId.value === null) return
    }
    addUserMessage(content)
    const placeholder = addAssistantPlaceholder()
    setSending(true)
    abortController = new AbortController()
    const req: ChatRequest = {
      conversation_id: currentConversationId.value ?? undefined,
      message: content,
      model: currentModel.value,
      thinking: thinking.value,
    }
    try {
      await chatApi.streamChat(req, buildSSEHandlers(placeholder), abortController.signal)
    } finally {
      setSending(false)
      abortController = null
    }
  }

  /**
   * 停止当前正在进行的流式生成(保留已生成内容)
   */
  function stopGeneration(): void {
    abortController?.abort()
  }

  /**
   * 基于最后一条用户消息重新生成 assistant 回复
   */
  async function regenerate(): Promise<void> {
    if (isSending.value) return
    // 显式校验会话存在,消除非空断言
    const convId = currentConversationId.value
    if (!convId) {
      error.value = '当前无会话,无法重新生成'
      return
    }
    let lastUserContent = ''
    for (let i = messages.value.length - 1; i >= 0; i--) {
      if (messages.value[i].role === 'user') {
        lastUserContent = messages.value[i].content
        break
      }
    }
    if (!lastUserContent) {
      error.value = '未找到用户消息,无法重新生成'
      return
    }
    const placeholder = addAssistantPlaceholder()
    setSending(true)
    abortController = new AbortController()
    const req: RegenerateRequest = {
      conversation_id: convId,
      model: currentModel.value,
      thinking: thinking.value,
    }
    try {
      await chatApi.regenerate(req, buildSSEHandlers(placeholder), abortController.signal)
    } finally {
      setSending(false)
      abortController = null
    }
  }

  /**
   * 推荐相似题目:基于指定 assistant 消息的前一条用户消息,检索向量库返回相似题目
   * @param messageId 目标 assistant 消息的 id,用于定位前一条用户消息并存储推荐结果
   */
  async function recommendQuestions(messageId: string): Promise<void> {
    const convId = currentConversationId.value
    if (!convId) {
      error.value = '当前无会话,无法推荐题目'
      return
    }
    // 找到目标 assistant 消息的索引
    const msgIndex = messages.value.findIndex((m) => m.id === messageId)
    if (msgIndex === -1) return
    const msg = messages.value[msgIndex]
    // 从该 assistant 消息往前找,找到最近的一条用户消息作为检索 query
    let queryContent = ''
    for (let i = msgIndex - 1; i >= 0; i--) {
      if (messages.value[i].role === 'user') {
        queryContent = messages.value[i].content
        break
      }
    }
    if (!queryContent) {
      error.value = '未找到用户消息,无法推荐题目'
      return
    }
    msg.loading_recommend = true
    try {
      const resp = await chatApi.recommendQuestions(convId, queryContent)
      msg.recommended_questions = resp.questions
    } catch (e: unknown) {
      error.value = `推荐题目失败: ${e instanceof Error ? e.message : '未知错误'}`
    } finally {
      msg.loading_recommend = false
    }
  }

  return {
    // state
    conversations,
    currentConversationId,
    messages,
    models,
    currentModel,
    thinking,
    isSending,
    error,
    // actions
    clearError,
    initModels,
    newConversation,
    switchConversation,
    deleteConversation,
    renameConversation,
    togglePinConversation,
    setModel,
    toggleThinking,
    loadConversations,
    sendMessage,
    stopGeneration,
    regenerate,
    recommendQuestions,
  }
})
