import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as documentApi from '../services/document'
import type { Chunk, Document } from '../types'

/**
 * 文档管理 store
 * 管理文档列表与上传/删除/重新索引操作,维护 loading 与 error 状态。
 * 同时维护"当前选中文档"及其切块列表,供文档详情右侧面板展示。
 *
 * 错误处理:error 暴露给 App 层 GlobalToast 统一展示
 * 重复请求防护:reindexingId 标记当前正在重新索引的文档 id
 */
export const useDocumentStore = defineStore('document', () => {
  // ===== state =====
  /** 文档列表 */
  const documents = ref<Document[]>([])
  /** 是否正在加载文档列表 */
  const loading = ref(false)
  /** 错误信息(无错误时为 null) */
  const error = ref<string | null>(null)
  /** 当前正在重新索引的文档 id(用于禁用按钮 + 显示 spinner) */
  const reindexingId = ref<string | null>(null)

  /** 当前选中的文档 id(右侧详情面板展示其切块内容,null 表示未选中) */
  const selectedId = ref<string | null>(null)
  /** 当前选中文档的切块列表(按 chunk_index 升序) */
  const chunks = ref<Chunk[]>([])
  /** 是否正在加载切块内容 */
  const chunksLoading = ref(false)

  // ===== actions =====
  /**
   * 获取文档列表
   */
  async function fetchDocuments(): Promise<void> {
    loading.value = true
    error.value = null
    try {
      documents.value = await documentApi.listDocuments()
    } catch (e: unknown) {
      error.value = e instanceof Error ? e.message : '获取文档列表失败'
    } finally {
      loading.value = false
    }
  }

  /**
   * 上传文档(上传成功后刷新列表)
   * @param file 待上传的文件
   * @param onProgress 上传进度回调,参数为 0-100 的百分比
   */
  async function uploadDocument(
    file: File,
    onProgress?: (percent: number) => void,
  ): Promise<void> {
    error.value = null
    try {
      await documentApi.uploadDocument(file, onProgress)
      await fetchDocuments()
    } catch (e: unknown) {
      error.value = e instanceof Error ? e.message : '上传文档失败'
      throw e
    }
  }

  /**
   * 删除文档(删除成功后刷新列表;若删的是当前选中文档则清空选中)
   */
  async function deleteDocument(id: string): Promise<void> {
    error.value = null
    try {
      await documentApi.deleteDocument(id)
      // 若删除的是当前选中文档,清空选中状态(切块列表已随文档级联删除)
      if (selectedId.value === id) {
        selectedId.value = null
        chunks.value = []
      }
      await fetchDocuments()
    } catch (e: unknown) {
      error.value = e instanceof Error ? e.message : '删除文档失败'
      throw e
    }
  }

  /**
   * 重新索引文档(成功后刷新列表;若重建的是当前选中文档则刷新其切块)
   * 设置 reindexingId 防止重复点击,DocumentItem 据此显示 spinner
   */
  async function reindexDocument(id: string): Promise<void> {
    // 防止重复点击
    if (reindexingId.value !== null) return
    error.value = null
    reindexingId.value = id
    try {
      await documentApi.reindexDocument(id)
      await fetchDocuments()
      // 若重建的是当前选中文档,重新拉取切块内容(切块数与内容可能变化)
      if (selectedId.value === id) {
        await loadChunks(id)
      }
    } catch (e: unknown) {
      error.value = e instanceof Error ? e.message : '重新索引失败'
      throw e
    } finally {
      reindexingId.value = null
    }
  }

  /**
   * 选中/取消选中文档
   * - 点击未选中的文档:加载其切块列表展示在右侧面板
   * - 点击已选中的文档:取消选中,清空右侧面板
   * @param id 文档唯一标识
   */
  async function selectDocument(id: string): Promise<void> {
    if (selectedId.value === id) {
      // 再次点击同一文档,取消选中
      selectedId.value = null
      chunks.value = []
      return
    }
    selectedId.value = id
    await loadChunks(id)
  }

  /**
   * 拉取指定文档的切块列表并写入 state
   * @param id 文档唯一标识
   */
  async function loadChunks(id: string): Promise<void> {
    chunksLoading.value = true
    chunks.value = []
    try {
      chunks.value = await documentApi.getDocumentChunks(id)
    } catch (e: unknown) {
      error.value = e instanceof Error ? e.message : '获取文档内容失败'
    } finally {
      chunksLoading.value = false
    }
  }

  /**
   * 清除错误状态
   * 供外部组件(GlobalToast)在消费错误后调用,遵守单向数据流:
   * state 只能由所属 store 的 action 修改,禁止外部直接赋值 documentStore.error = null
   */
  function clearError(): void {
    error.value = null
  }

  return {
    // state
    documents,
    loading,
    error,
    reindexingId,
    selectedId,
    chunks,
    chunksLoading,
    // actions
    fetchDocuments,
    uploadDocument,
    deleteDocument,
    reindexDocument,
    selectDocument,
    loadChunks,
    clearError,
  }
})
