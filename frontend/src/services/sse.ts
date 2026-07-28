import { baseURL } from './http'
import {
  SSE_ERROR_NETWORK,
  SSE_ERROR_READ,
  SSE_ERROR_READ_TIMEOUT,
  SSE_ERROR_UNKNOWN,
  SSE_READ_TIMEOUT_MS,
  sseRequestError,
} from '../config'
import type { Source } from '../types'

/** SSE 事件回调集合 */
export interface SSEHandlers {
  onDelta: (content: string) => void
  onDone: (data: { conversation_id?: string; message_id?: string }) => void
  onError: (message: string) => void
  /** 中断回调(用户主动 abort 时触发,与 onError 分离,语义清晰)
   * 若未提供则降级为 onDone({}),保证向后兼容
   */
  onAbort?: () => void
  /** 工具使用事件(由后端 tool_use 事件触发) */
  onToolUse?: (toolUsage: {
    tool_name: string
    page_count: number
    results?: { title: string; url: string }[]
  }) => void
  /** 引用来源事件(由后端 source 事件触发,携带本次回复引用的来源列表) */
  onSource?: (sources: Source[]) => void
}

// ===== SSE 事件 data 类型守卫 =====
// 替代 `data as {...}` 断言,运行时数据结构变化有编译期保护
function isDeltaData(d: unknown): d is { content: string } {
  return typeof (d as { content?: unknown } | null)?.content === 'string'
}

function isDoneData(d: unknown): d is { conversation_id?: string; message_id?: string } {
  const obj = d as { conversation_id?: unknown; message_id?: unknown } | null
  if (obj === null || typeof obj !== 'object') return false
  if (obj.conversation_id !== undefined && typeof obj.conversation_id !== 'string') return false
  if (obj.message_id !== undefined && typeof obj.message_id !== 'string') return false
  return true
}

function isErrorData(d: unknown): d is { message: string } {
  return typeof (d as { message?: unknown } | null)?.message === 'string'
}

function isToolUseData(d: unknown): d is {
  tool_name?: string
  page_count?: number
  results?: { title: string; url: string }[]
} {
  const obj = d as Record<string, unknown> | null
  if (obj === null || typeof obj !== 'object') return false
  if (obj.tool_name !== undefined && typeof obj.tool_name !== 'string') return false
  if (obj.page_count !== undefined && typeof obj.page_count !== 'number') return false
  if (obj.results !== undefined && !Array.isArray(obj.results)) return false
  return true
}

function isSourceData(d: unknown): d is { sources?: Source[] } {
  const obj = d as { sources?: unknown } | null
  if (obj === null || typeof obj !== 'object') return false
  if (obj.sources === undefined) return true
  return Array.isArray(obj.sources)
}

/** 读超时 reject 内部使用的错误标识(避免与正常 Error.message 冲突) */
const SSE_READ_TIMEOUT_ERROR_TAG = '__SSE_READ_TIMEOUT__'

/**
 * 带超时的 reader.read() 包装
 * 用 Promise.race 让 read() 与 setTimeout 竞争:
 * - read() 先 resolve:正常返回数据,.finally 清理定时器,下次循环重新计时
 * - setTimeout 先 reject:后端静默挂起,抛出 SSE_READ_TIMEOUT_ERROR_TAG 错误
 * @param reader 流读取器
 * @param timeoutMs 超时毫秒,超时后 reject 以中断等待
 */
function readWithTimeout(
  reader: ReadableStreamDefaultReader<Uint8Array>,
  timeoutMs: number,
): Promise<ReadableStreamReadResult<Uint8Array>> {
  let timerId: number | undefined
  const timeoutPromise = new Promise<never>((_, reject) => {
    timerId = window.setTimeout(() => {
      reject(new Error(SSE_READ_TIMEOUT_ERROR_TAG))
    }, timeoutMs)
  })
  return Promise.race([reader.read(), timeoutPromise]).finally(() => {
    if (timerId !== undefined) clearTimeout(timerId)
  })
}

/**
 * 基于 fetch + ReadableStream 的 SSE POST 请求封装
 * 后端以 text/event-stream 返回,事件块之间以空行(\n\n)分隔
 * @param url 相对 baseURL 的路径,如 /chat/stream
 * @param body 请求体(会被 JSON.stringify)
 * @param handlers delta/done/error/abort 回调
 * @param signal 可选的中断信号,abort 时优先调用 onAbort(若有)
 */
export async function streamSSE(
  url: string,
  body: unknown,
  handlers: SSEHandlers,
  signal?: AbortSignal,
): Promise<void> {
  let response: Response
  try {
    response = await fetch(baseURL + url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
      },
      body: JSON.stringify(body),
      signal,
    })
  } catch (err) {
    // fetch 失败或被中断:abort 时 signal.aborted 为 true
    if (signal?.aborted) {
      // 用户主动中断:走独立的 onAbort 通道,不再混入 onError
      handlers.onAbort ? handlers.onAbort() : handlers.onDone({})
    } else {
      handlers.onError(err instanceof Error ? err.message : SSE_ERROR_NETWORK)
    }
    return
  }

  if (!response.ok || !response.body) {
    handlers.onError(sseRequestError(response.status))
    return
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  try {
    while (true) {
      // 每次读取前检查是否已中断
      if (signal?.aborted) {
        handlers.onAbort ? handlers.onAbort() : handlers.onDone({})
        return
      }
      // 用 Promise.race 让 read() 与超时竞争:
      // 后端正常推送 delta 间隔远小于 SSE_READ_TIMEOUT_MS;
      // 若后端静默挂起(网络抖动 / 进程僵死),超时分支先到,主动报错避免前端无限等待。
      const { done, value } = await readWithTimeout(reader, SSE_READ_TIMEOUT_MS)
      if (done) break
      buffer += decoder.decode(value, { stream: true })

      // 按空行分割完整事件块并逐块解析
      let sepIndex = buffer.indexOf('\n\n')
      while (sepIndex !== -1) {
        const chunk = buffer.slice(0, sepIndex)
        buffer = buffer.slice(sepIndex + 2)
        parseSSEChunk(chunk, handlers)
        sepIndex = buffer.indexOf('\n\n')
      }
    }
    // 处理流末尾残余的最后一个事件块
    if (buffer.trim()) {
      parseSSEChunk(buffer, handlers)
    }
  } catch (err) {
    if (signal?.aborted) {
      handlers.onAbort ? handlers.onAbort() : handlers.onDone({})
    } else if (err instanceof Error && err.message === SSE_READ_TIMEOUT_ERROR_TAG) {
      // 读超时:后端长时间无数据推送,主动报错让用户感知
      handlers.onError(SSE_ERROR_READ_TIMEOUT)
    } else {
      handlers.onError(err instanceof Error ? err.message : SSE_ERROR_READ)
    }
  } finally {
    try {
      reader.releaseLock()
    } catch {
      /* 忽略重复释放 */
    }
  }
}

/**
 * 解析单个 SSE 事件块,根据 event 字段分发到对应 handler
 * 块内形如:
 *   event: delta
 *   data: {"content":"..."}
 */
function parseSSEChunk(chunk: string, handlers: SSEHandlers): void {
  const lines = chunk.split('\n')
  let event = 'message'
  const dataLines: string[] = []
  for (const line of lines) {
    if (line.startsWith('event:')) {
      event = line.slice(6).trim()
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).trim())
    }
  }
  const dataStr = dataLines.join('\n')
  if (!dataStr) return

  let data: unknown
  try {
    data = JSON.parse(dataStr)
  } catch {
    return
  }

  switch (event) {
    case 'delta':
      if (isDeltaData(data)) {
        handlers.onDelta(data.content)
      }
      break
    case 'done':
      if (isDoneData(data)) {
        handlers.onDone(data)
      }
      break
    case 'error':
      handlers.onError(isErrorData(data) ? data.message : SSE_ERROR_UNKNOWN)
      break
    case 'tool_use':
      if (handlers.onToolUse && isToolUseData(data)) {
        handlers.onToolUse({
          tool_name: data.tool_name ?? '',
          page_count: data.page_count ?? 0,
          results: data.results,
        })
      }
      break
    case 'source':
      if (handlers.onSource && isSourceData(data)) {
        handlers.onSource(data.sources ?? [])
      }
      break
    default:
      // 忽略未知事件
      break
  }
}
