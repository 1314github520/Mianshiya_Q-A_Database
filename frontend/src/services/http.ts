import axios, { type AxiosRequestConfig } from 'axios'
import {
  AXIOS_ERRCODE_TIMEOUT,
  HTTP_ERROR_DEFAULT,
  HTTP_ERROR_NO_RESPONSE,
  HTTP_ERROR_TIMEOUT,
  HTTP_TIMEOUT_MS,
  httpStatusError,
} from '../config'

/** API 基础路径,取自环境变量,默认 /api */
export const baseURL = import.meta.env.VITE_API_BASE || '/api'

const instance = axios.create({ baseURL, timeout: HTTP_TIMEOUT_MS })

// 请求拦截器:预留鉴权头等公共处理入口
instance.interceptors.request.use(
  (config) => config,
  (error) => Promise.reject(error),
)

// 响应拦截器:统一解包 data,直接返回后端业务数据
instance.interceptors.response.use(
  (response) => response.data,
  (error) => {
    // 组装可读错误消息后统一抛出 Error
    let message = HTTP_ERROR_DEFAULT
    if (error?.code === AXIOS_ERRCODE_TIMEOUT) {
      message = HTTP_ERROR_TIMEOUT
    } else if (error?.response) {
      const { status, data } = error.response
      // 后端错误结构兼容:
      // - AppException: { code, message, detail }
      // - FastAPI 默认 422: { detail: [...] }
      // - FastAPI 默认 500: { detail: "..." }
      const apiMsg = data?.message ?? extractDetail(data?.detail)
      message = apiMsg || httpStatusError(status)
    } else if (error?.request) {
      message = HTTP_ERROR_NO_RESPONSE
    } else if (error instanceof Error) {
      message = error.message
    }
    return Promise.reject(new Error(message))
  },
)

/**
 * 从 FastAPI 的 detail 字段提取可读错误消息
 * - 字符串:直接返回
 * - 数组(422 校验错误):拼接每项的 msg 字段
 * - 其他:返回空字符串,交由上层兜底
 */
function extractDetail(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((item) => item?.msg ?? '')
      .filter(Boolean)
      .join('; ')
  }
  return ''
}

/**
 * 由于响应拦截器已统一解包 response.data,
 * 这里通过类型映射让调用方直接拿到业务数据,无需再 .data
 */
type Http = {
  get<T = unknown>(url: string, config?: AxiosRequestConfig): Promise<T>
  post<T = unknown>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T>
  put<T = unknown>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T>
  patch<T = unknown>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T>
  delete<T = unknown>(url: string, config?: AxiosRequestConfig): Promise<T>
}

export const http = instance as unknown as Http

export default http
