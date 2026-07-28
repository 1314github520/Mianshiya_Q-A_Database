/**
 * 应用全局配置常量
 * 集中管理品牌名、版本号、UI 文案等,避免硬编码散落各组件
 */
import { version } from '../package.json'

/** 应用名称(面试鸭题库问答助手) */
export const APP_NAME = '面试鸭'

/** 应用名称缩写(用于 logo、头像等) */
export const APP_SHORT_NAME = '鸭'

/** assistant 头像文字 */
export const ASSISTANT_AVATAR_TEXT = '鸭'

/** 应用版本号(取自 package.json) */
export const APP_VERSION = version

/** 空会话欢迎语 */
export const WELCOME_TITLE = '你好,我是面试鸭'
export const WELCOME_SUBTITLE = '上传题库后,问我任何面试题'

/** 复制操作反馈显示时长(ms) */
export const COPY_FEEDBACK_MS = 1500

/** 全局 Toast 自动消失时长(ms) */
export const TOAST_AUTO_CLOSE_MS = 4000

/** 聊天输入框最大字符数(防止超长请求导致后端 413/超时) */
export const MAX_INPUT_LENGTH = 8000

/** HTTP 请求超时时间(ms) */
export const HTTP_TIMEOUT_MS = 30000

/** 文档上传/重新索引超时时间(ms)
 * 上传后后端需完成:解析(Mineru/降级)→切块→向量化→BM25 索引,
 * 大文件(接近 10MB)可能耗时 60-120s,需要比普通接口更长的超时
 */
export const DOCUMENT_TIMEOUT_MS = 300000

/**
 * 格式化错误消息为展示文本
 * @param msg 原始错误消息
 * @returns 格式化后的错误文本
 */
export function formatErrorMessage(msg: string): string {
  return `\n\n[出错: ${msg}]`
}

// ===== 会话时间分组 =====
/** 会话列表按时间分组标签(同时用作分组顺序的 key) */
export const TIME_GROUP_TODAY = '今天'
export const TIME_GROUP_YESTERDAY = '昨天'
export const TIME_GROUP_RECENT = '7天内'
export const TIME_GROUP_EARLIER = '更早'
/** 时间分组顺序(用于 groupedConversations 的 key 顺序) */
export const TIME_GROUP_ORDER = [
  TIME_GROUP_TODAY,
  TIME_GROUP_YESTERDAY,
  TIME_GROUP_RECENT,
  TIME_GROUP_EARLIER,
] as const
/** 一天的毫秒数 */
export const ONE_DAY_MS = 24 * 60 * 60 * 1000
/** "最近"分组的阈值天数(<=此值视为最近) */
export const RECENT_DAYS_THRESHOLD = 7

// ===== HTTP 错误消息文案 =====
export const HTTP_ERROR_DEFAULT = '请求失败,请稍后重试'
export const HTTP_ERROR_TIMEOUT = '请求超时,请检查网络后重试'
export const HTTP_ERROR_NO_RESPONSE = '网络异常,服务器未响应'
/** axios 超时错误码(用于识别 ECONNABORTED) */
export const AXIOS_ERRCODE_TIMEOUT = 'ECONNABORTED'
/** HTTP 状态码错误消息模板 */
export function httpStatusError(status: number): string {
  return `请求失败 (${status})`
}

// ===== SSE 错误消息文案 =====
export const SSE_ERROR_NETWORK = '网络请求失败'
export const SSE_ERROR_READ = '读取流失败'
export const SSE_ERROR_UNKNOWN = '未知错误'
/** 读超时(后端长时间无数据推送)错误文案 */
export const SSE_ERROR_READ_TIMEOUT = '服务器响应超时,请稍后重试'
/** SSE 单次 read() 超时阈值(毫秒)
 * 后端正常推送 delta 间隔远小于此值;超过则视为流挂起,主动报错避免前端无限等待。
 * LLM 首字延迟通常 < 5s,长 prompt 也极少超过 30s,60s 留足冗余。
 */
export const SSE_READ_TIMEOUT_MS = 60000
/** SSE HTTP 响应错误模板 */
export function sseRequestError(status: number): string {
  return `流式请求失败 (${status})`
}

// ===== 文档上传与展示 =====
/** 文档上传大小上限(MB) */
export const MAX_UPLOAD_SIZE_MB = 10

/** 允许的文件扩展名(与后端 ALLOWED_EXTENSIONS 保持一致)
 * 题库场景:支持纯文本(.txt/.md)与二进制文档(.pdf/.docx/.doc)
 * 纯文本直接按 Q:/A: 格式解析;PDF/Word 先经 MinerU 提取文本再解析
 */
export const ALLOWED_EXTENSIONS = ['.txt', '.md', '.pdf', '.docx', '.doc'] as const

/** 文档状态映射:status -> { label, color }
 * 颜色使用语义常量,与 style.css 的 CSS 变量保持一致
 */
export const DOCUMENT_STATUS_MAP: Record<string, { label: string; color: string }> = {
  pending: { label: '待处理', color: 'var(--color-warning, #e6a23c)' },
  processing: { label: '处理中', color: 'var(--color-primary, #409eff)' },
  ready: { label: '已就绪', color: 'var(--color-success, #67c23a)' },
  failed: { label: '失败', color: 'var(--color-danger, #f56c6c)' },
}
