import type { AxiosProgressEvent } from 'axios'
import http from './http'
import { DOCUMENT_TIMEOUT_MS } from '../config'
import type {
  Chunk,
  Document,
  DocumentReindexResponse,
  DocumentUploadResponse,
} from '../types'

/** 接口路径集中管理,便于后端路由变更时统一修改 */
const ENDPOINTS = {
  documents: '/documents/',
  upload: '/documents/upload',
  document: (id: string) => `/documents/${id}`,
  reindex: (id: string) => `/documents/${id}/reindex`,
  chunks: (id: string) => `/documents/${id}/chunks`,
} as const

/**
 * 文档管理接口层
 * 注意:http 响应拦截器已统一解包 data,因此调用方无需再 .data
 */

/** 上传文档(支持上传进度回调)
 * 使用独立的长超时(DOCUMENT_TIMEOUT_MS=5min),因为上传后后端需完成
 * 解析→切块→向量化→BM25 索引,大文件可能耗时 60-120s
 */
export function uploadDocument(
  file: File,
  onProgress?: (percent: number) => void,
): Promise<DocumentUploadResponse> {
  const formData = new FormData()
  formData.append('file', file)
  return http.post<DocumentUploadResponse>(ENDPOINTS.upload, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: DOCUMENT_TIMEOUT_MS,
    onUploadProgress: (e: AxiosProgressEvent) => {
      if (onProgress && e.total) {
        onProgress(Math.round((e.loaded / e.total) * 100))
      }
    },
  })
}

/** 获取文档列表 */
export function listDocuments(): Promise<Document[]> {
  return http.get<Document[]>(ENDPOINTS.documents)
}

/** 获取文档的全部切块(按 chunk_index 升序)
 * 题库场景下每块对应一道题,返回 question/answer 结构化字段,
 * 前端据此渲染题目卡片供用户查看文档内容。
 */
export function getDocumentChunks(id: string): Promise<Chunk[]> {
  return http.get<Chunk[]>(ENDPOINTS.chunks(id))
}

/** 删除文档 */
export function deleteDocument(id: string): Promise<void> {
  return http.delete<void>(ENDPOINTS.document(id))
}

/** 重新索引文档
 * 使用独立的长超时(DOCUMENT_TIMEOUT_MS=5min),因为重新索引需要
 * 重新解析→切块→向量化→BM25 索引,耗时与上传相当
 */
export function reindexDocument(id: string): Promise<DocumentReindexResponse> {
  return http.post<DocumentReindexResponse>(ENDPOINTS.reindex(id), undefined, {
    timeout: DOCUMENT_TIMEOUT_MS,
  })
}
