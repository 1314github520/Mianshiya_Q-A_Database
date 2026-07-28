/**
 * 练习评估 Pinia store
 *
 * 状态机:
 * - idle:未开始(默认)
 * - starting:正在抽题(POST /start 中)
 * - answering:答题中(展示题目列表,等待用户作答)
 * - submitting:正在评估某题(POST /submit 中,显示 loading)
 * - done:全部题目已提交,展示最终评分结果
 *
 * 设计:
 * - 一次练习 = 一次会话(sessionId),所有题目属于该会话
 * - 评估是逐题串行的:用户写完一题答案 → 点击提交 → 等待评分 → 进入下一题
 * - 切换文档或退出问答会清空 sessionId 与题目列表
 */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import type {
  PracticeQuestion,
  PracticeSessionListItem,
  PracticeSessionResult,
} from '../types'
import {
  discardPracticeSession as discardPracticeSessionApi,
  generatePracticeSummary as generatePracticeSummaryApi,
  getPracticeResult,
  listPracticeSessions as listPracticeSessionsApi,
  startPractice as startPracticeApi,
  submitAnswer as submitAnswerApi,
} from '../services/practice'

export type PracticeStage =
  | 'idle'
  | 'starting'
  | 'answering'
  | 'submitting'
  | 'done'

export const usePracticeStore = defineStore('practice', () => {
  // ===== 会话元数据 =====
  /** 当前练习会话 id(后端生成) */
  const sessionId = ref<string | null>(null)
  /** 选定的文档 id */
  const documentId = ref<string | null>(null)
  /** 选定的文档名(冗余存储,UI 展示用) */
  const documentName = ref<string | null>(null)
  /** 抽中的全部题目(从 /start 响应一次性加载) */
  const questions = ref<PracticeQuestion[]>([])
  /** 当前正在作答的题目索引(0 起) */
  const currentIndex = ref(0)
  /** 评估用的 LLM 模型 id(从 chat store 同步) */
  const model = ref<string>('')
  /** 评估用的深度思考开关 */
  const thinking = ref(false)

  // ===== 状态机 =====
  const stage = ref<PracticeStage>('idle')
  /** 全局错误信息(顶部错误条展示) */
  const error = ref<string | null>(null)

  // ===== 历史记录 =====
  /** 当前文档的历史练习会话列表(按时间倒序) */
  const sessions = ref<PracticeSessionListItem[]>([])
  /** 是否正在加载历史列表 */
  const sessionsLoading = ref(false)

  // ===== 整体评语 =====
  /** 当前会话的 LLM 整体评语(练习完成后由后端生成) */
  const summary = ref<string | null>(null)
  /** 是否正在生成/拉取整体评语 */
  const summaryLoading = ref(false)
  /** 整体评语是否已尝试生成(避免重复触发自动总结) */
  const summaryRequested = ref(false)

  // ===== 衍生 =====
  /** 已完成评估的题目(有 score 的) */
  const completedQuestions = computed(() =>
    questions.value.filter((q) => q.score !== null),
  )
  /** 当前题 */
  const currentQuestion = computed(() =>
    questions.value[currentIndex.value] ?? null,
  )
  /** 进度:已完成 / 总数(0-1) */
  const progress = computed(() => {
    if (questions.value.length === 0) return 0
    return completedQuestions.value.length / questions.value.length
  })
  /** 是否全部完成 */
  const isAllDone = computed(
    () =>
      questions.value.length > 0 &&
      completedQuestions.value.length === questions.value.length,
  )
  /** 平均分(已完成题目) */
  const averageScore = computed(() => {
    const completed = completedQuestions.value
    if (completed.length === 0) return null
    const sum = completed.reduce((acc, q) => acc + (q.score ?? 0), 0)
    return Math.round((sum / completed.length) * 100) / 100
  })

  // ===== 行为 =====

  /**
   * 开始一次新练习:调 /start → 写 store。
   * @param docId 选定文档 id(避免与 store 内的 documentId ref 遮蔽)
   * @param questionCount 抽题数量(1-10)
   */
  async function startPractice(
    docId: string,
    questionCount: number,
  ): Promise<void> {
    if (stage.value === 'starting') return
    error.value = null
    stage.value = 'starting'
    try {
      const resp = await startPracticeApi({
        document_id: docId,
        question_count: questionCount,
        model: model.value,
        thinking: thinking.value,
      })
      sessionId.value = resp.session_id
      documentId.value = resp.document_id
      documentName.value = resp.document_name
      questions.value = resp.questions
      currentIndex.value = 0
      stage.value = 'answering'
      // 开始新练习后刷新该文档的历史记录(新会话已在服务端写入)
      void loadSessions(resp.document_id)
    } catch (e) {
      error.value = e instanceof Error ? e.message : '开始练习失败'
      stage.value = 'idle'
      throw e
    }
  }

  /**
   * 提交当前题答案并触发评估。
   * 评估成功后,自动 currentIndex++ 进入下一题;若已全部完成,切到 done 阶段
   * 并自动触发整体评语生成(RAG + LLM 总结)。
   * @param userAnswer 用户输入的答案
   */
  async function submitCurrentAnswer(userAnswer: string): Promise<void> {
    if (!sessionId.value) {
      throw new Error('会话未开始')
    }
    const q = currentQuestion.value
    if (!q) return
    if (stage.value === 'submitting') return
    error.value = null
    stage.value = 'submitting'
    try {
      // 先在本地把用户答案写进 store(乐观更新,等待评估覆盖)
      q.user_answer = userAnswer
      const resp = await submitAnswerApi(sessionId.value, {
        question_id: q.id,
        user_answer: userAnswer,
        model: model.value,
        thinking: thinking.value,
      })
      // 退出问答后端返回的 score/feedback 覆盖本地状态
      const target = questions.value.find((item) => item.id === q.id)
      if (target) {
        target.score = resp.score
        target.feedback = resp.feedback
        target.completed_at = resp.completed_at
      }
      // 自动推进到下一题
      if (currentIndex.value < questions.value.length - 1) {
        currentIndex.value += 1
        stage.value = 'answering'
      } else {
        stage.value = 'done'
        // 全部题评估完成,自动触发整体评语(后台异步,不阻塞 UI 切到 Summary 视图)
        void generateSummary()
      }
    } catch (e) {
      error.value = e instanceof Error ? e.message : '提交评估失败'
      stage.value = 'answering'
      throw e
    }
  }

  /**
   * 清空 store,回到 idle。
   * 注意:**不删除**后端会话(已完成的成绩需要保留在历史列表中)。
   * 若需要"作废"未完成的会话,调用 ``discardCurrent()``。
   */
  function reset(): void {
    sessionId.value = null
    documentId.value = null
    documentName.value = null
    questions.value = []
    currentIndex.value = 0
    stage.value = 'idle'
    error.value = null
    // 整体评语相关状态一并清空,避免下次进入"再来一次"时残留
    summary.value = null
    summaryLoading.value = false
    summaryRequested.value = false
  }

  /**
   * 作废当前未完成的练习:调后端删除会话及题目 → 清空 store → 刷新历史列表。
   * 适用场景:用户主动点击"重新开始"或"返回文档"放弃未做完的练习,
   * 确保该次会话不会出现在历史记录中。
   *
   * 安全策略:
   * - stage='done' 时不删(已完成,保留成绩)
   * - stage='starting' 且 sessionId 未就绪时也安全(无 sessionId 会跳过删除)
   * - 静默处理删除失败(网络异常不应阻塞退出流程)
   * - 保留 documentId 用于刷新历史列表(reset 后再异步加载)
   */
  async function discardCurrent(): Promise<void> {
    const sid = sessionId.value
    const docIdForRefresh = documentId.value
    const shouldDiscard = sid !== null && stage.value !== 'done'
    if (shouldDiscard) {
      try {
        await discardPracticeSessionApi(sid)
      } catch (e) {
        // 静默:用户意图是"作废并退出",即使删除失败也继续走退出流程
        console.warn('[practice] discard session failed:', e)
      }
    }
    reset()
    // 刷新该文档的历史列表(去除已作废的会话,保持 UI 与后端一致)
    if (docIdForRefresh) {
      void loadSessions(docIdForRefresh)
    }
  }

  /**
   * 手动删除指定历史练习记录(已完成的成绩也可删除)。
   * 与 ``discardCurrent`` 的区别:本方法不改变当前 store 状态,只从列表中移除该项。
   *
   * @param targetSessionId 要删除的会话 id
   * @throws 后端删除失败时抛错(由调用方决定是否提示)
   */
  async function deleteSession(targetSessionId: string): Promise<void> {
    await discardPracticeSessionApi(targetSessionId)
    // 本地列表中移除该项,避免重新拉取整张表
    sessions.value = sessions.value.filter((s) => s.session_id !== targetSessionId)
  }

  /**
   * 跳转到指定题目(允许回顾已答题目,不改 currentIndex 的合法性)。
   * @param index 题目索引(0 起)
   */
  function gotoQuestion(index: number): void {
    if (index < 0 || index >= questions.value.length) return
    currentIndex.value = index
  }

  /** 同步当前对话模型与深度思考开关(由 chat store 调用) */
  function syncModel(modelId: string, enableThinking: boolean): void {
    model.value = modelId
    thinking.value = enableThinking
  }

  /** 拉取会话结果(用于刷新页面或外部触发) */
  async function fetchResult(): Promise<PracticeSessionResult | null> {
    if (!sessionId.value) return null
    const detail = await getPracticeResult(sessionId.value)
    // 同步后端已缓存的 summary,避免 Summary 视图空白
    summary.value = detail.summary ?? null
    if (detail.summary) {
      summaryRequested.value = true
    }
    return detail
  }

  /**
   * 生成/拉取当前会话的整体评语(由 LLM 汇总所有题表现得到)。
   * 适用场景:
   * - 全部题评估完成后自动触发(由 submitCurrentAnswer 内部调用)
   * - 用户手动点"重新生成评语"按钮
   * - 刷新页面后通过 fetchResult 拉取已缓存的 summary
   *
   * 防重入:``summaryRequested`` 标记保证一次会话只自动触发一次自动生成;
   * 手动重试可绕过该标记。
   *
   * @param force 强制重新生成(忽略 summaryRequested 与已有 summary 缓存)
   */
  async function generateSummary(force: boolean = false): Promise<void> {
    const sid = sessionId.value
    if (!sid) return
    if (summaryLoading.value) return
    if (!force && summaryRequested.value) return
    summaryLoading.value = true
    summaryRequested.value = true
    try {
      const resp = await generatePracticeSummaryApi(sid, {
        model: model.value,
        thinking: thinking.value,
      })
      summary.value = resp.summary
    } catch (e) {
      // 失败时写 error,前端可让用户重试
      error.value = e instanceof Error ? e.message : '生成整体评语失败'
      // 失败重置标记,允许下次重试
      summaryRequested.value = false
    } finally {
      summaryLoading.value = false
    }
  }

  /**
   * 加载指定文档的历史练习会话列表。
   * 失败时静默写 error,不抛错(列表为空也不影响主流程)。
   * @param docId 文档 id
   */
  async function loadSessions(docId: string): Promise<void> {
    sessionsLoading.value = true
    try {
      const resp = await listPracticeSessionsApi(docId)
      sessions.value = resp.sessions
    } catch (e) {
      error.value = e instanceof Error ? e.message : '加载历史练习失败'
      sessions.value = []
    } finally {
      sessionsLoading.value = false
    }
  }

  /**
   * 恢复某次历史练习:拉取该会话的题目详情 + 答案 + 评分,回填 store,
   * 并切到 answering/done 阶段(根据是否全部完成决定)。
   * @param sessionId 目标会话 id
   */
  async function resumeSession(targetSessionId: string): Promise<void> {
    error.value = null
    try {
      const detail = await getPracticeResult(targetSessionId)
      sessionId.value = detail.session_id
      documentId.value = detail.document_id
      documentName.value = detail.document_name
      questions.value = detail.questions
      // 同步服务端已缓存的整体评语(若已完成并已生成)
      summary.value = detail.summary ?? null
      summaryRequested.value = detail.summary ? true : false
      // 定位到第一道未完成的题(便于继续作答);若全部完成则停在最后一题
      const firstUnfinished = detail.questions.findIndex(
        (q) => q.score === null,
      )
      if (firstUnfinished === -1) {
        currentIndex.value = Math.max(0, detail.questions.length - 1)
        stage.value = 'done'
        // 恢复已完成会话时,若尚无 summary,自动生成(再次进入时 user 期望看到)
        if (!detail.summary) {
          void generateSummary()
        }
      } else {
        currentIndex.value = firstUnfinished
        stage.value = 'answering'
      }
    } catch (e) {
      error.value = e instanceof Error ? e.message : '恢复历史练习失败'
      throw e
    }
  }

  return {
    // 状态
    sessionId,
    documentId,
    documentName,
    questions,
    currentIndex,
    model,
    thinking,
    stage,
    error,
    sessions,
    sessionsLoading,
    summary,
    summaryLoading,
    summaryRequested,
    // 衍生
    currentQuestion,
    completedQuestions,
    progress,
    isAllDone,
    averageScore,
    // 行为
    startPractice,
    submitCurrentAnswer,
    reset,
    discardCurrent,
    gotoQuestion,
    syncModel,
    fetchResult,
    loadSessions,
    resumeSession,
    deleteSession,
    generateSummary,
  }
})
