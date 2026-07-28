<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ChevronDown,
  ChevronRight,
  FileQuestion,
  FileText,
  Loader2,
  X,
} from 'lucide-vue-next'
import { useDocumentStore } from '../../stores/document'
import { DOCUMENT_STATUS_MAP } from '../../config'
import { formatSize, formatTime } from '../../utils/format'

const documentStore = useDocumentStore()

/** 当前选中的文档对象(从 documents 列表中按 selectedId 查找) */
const selectedDoc = computed(() =>
  documentStore.documents.find((d) => d.id === documentStore.selectedId) ?? null,
)

/** 状态展示信息(标签 + 颜色),未知状态回退为灰色 */
const statusInfo = computed(() => {
  if (!selectedDoc.value) return null
  const info = DOCUMENT_STATUS_MAP[selectedDoc.value.status]
  return info ?? { label: selectedDoc.value.status, color: 'var(--color-text-secondary, #909399)' }
})

/** 文档是否处于"未就绪"状态(无切块内容可展示) */
const isNotReady = computed(
  () => selectedDoc.value && selectedDoc.value.status !== 'ready',
)

/** 展开答案的题目 id 集合(默认全部折叠,用户可点击展开) */
const expandedIds = ref<Set<string>>(new Set())

/** 切换某道题的展开/折叠状态 */
function toggleChunk(id: string): void {
  if (expandedIds.value.has(id)) {
    expandedIds.value.delete(id)
  } else {
    expandedIds.value.add(id)
  }
}

/** 切换文档时清空展开状态 */
watch(() => documentStore.selectedId, () => {
  expandedIds.value.clear()
})

/** 关闭右侧详情面板(取消选中) */
function closePanel(): void {
  // selectDocument 内部检测到同一 id 会取消选中
  if (documentStore.selectedId) {
    void documentStore.selectDocument(documentStore.selectedId)
  }
}
</script>

<template>
  <div class="document-detail">
    <!-- 未选中态:空提示 -->
    <div v-if="!selectedDoc" class="empty-state">
      <FileText class="empty-icon" :size="48" />
      <p class="empty-title">未选择文档</p>
      <p class="empty-hint">点击左侧列表中的文档以查看其题目内容</p>
    </div>

    <template v-else>
      <!-- 文档头部:名称 + 元信息 + 关闭按钮 -->
      <div class="detail-header">
        <div class="header-main">
          <div class="header-title-row">
            <FileText class="header-icon" :size="20" />
            <span class="header-name" :title="selectedDoc.original_name">
              {{ selectedDoc.original_name }}
            </span>
            <span
              v-if="statusInfo"
              class="status-badge"
              :style="{ color: statusInfo.color, borderColor: statusInfo.color }"
            >
              {{ statusInfo.label }}
            </span>
          </div>
          <div class="header-meta">
            <span>{{ formatSize(selectedDoc.size) }}</span>
            <span class="meta-sep">·</span>
            <span>{{ selectedDoc.chunk_count }} 道题</span>
            <span class="meta-sep">·</span>
            <span>{{ formatTime(selectedDoc.created_at) }}</span>
          </div>
        </div>
        <button class="close-btn" title="关闭" aria-label="关闭" @click="closePanel">
          <X :size="18" />
        </button>
      </div>

      <!-- 未就绪态:状态提示(processing/pending/failed) -->
      <div v-if="isNotReady" class="not-ready">
        <Loader2
          v-if="selectedDoc.status === 'processing' || selectedDoc.status === 'pending'"
          class="not-ready-icon spinning"
          :size="28"
        />
        <FileQuestion v-else :size="28" class="not-ready-icon" />
        <p class="not-ready-text">
          <template v-if="selectedDoc.status === 'processing' || selectedDoc.status === 'pending'">
            文档正在处理中,请稍后再查看内容
          </template>
          <template v-else-if="selectedDoc.status === 'failed'">
            文档处理失败,无法查看内容
          </template>
          <template v-else>文档暂不可查看</template>
        </p>
      </div>

      <!-- 加载中:骨架屏 -->
      <div v-else-if="documentStore.chunksLoading" class="skeleton-list">
        <div v-for="i in 4" :key="i" class="skeleton-card">
          <div class="skeleton-line short"></div>
          <div class="skeleton-line long"></div>
          <div class="skeleton-line medium"></div>
        </div>
      </div>

      <!-- 内容主体:题目卡片列表(可滚动) -->
      <div v-else-if="documentStore.chunks.length > 0" class="chunk-list">
        <div
          v-for="chunk in documentStore.chunks"
          :key="chunk.id"
          class="chunk-card"
        >
          <!-- 题目头部:序号徽章 + 题目文本 + 折叠按钮 + 页码 -->
          <div class="chunk-header" @click="toggleChunk(chunk.id)">
            <div class="chunk-header-main">
              <span class="chunk-index" :title="`第 ${chunk.chunk_index + 1} 题`">
                {{ chunk.chunk_index + 1 }}
              </span>
              <span class="chunk-question">{{ chunk.question || '(无题干)' }}</span>
            </div>
            <div class="chunk-header-side">
              <span v-if="chunk.page !== null" class="chunk-page" title="来源页码">
                P{{ chunk.page }}
              </span>
              <button
                class="toggle-btn"
                :title="expandedIds.has(chunk.id) ? '收起答案' : '展开答案'"
                :aria-label="expandedIds.has(chunk.id) ? '收起答案' : '展开答案'"
              >
                <ChevronDown
                  v-if="expandedIds.has(chunk.id)"
                  :size="16"
                />
                <ChevronRight v-else :size="16" />
              </button>
            </div>
          </div>
          <!-- 答案区(默认折叠,点击题目头部可展开) -->
          <div v-if="expandedIds.has(chunk.id)" class="chunk-answer">
            <div class="answer-label">参考答案</div>
            <pre class="answer-text">{{ chunk.answer || '(无答案)' }}</pre>
          </div>
        </div>
      </div>

      <!-- 空内容:已就绪但无切块(理论不应发生,兜底) -->
      <div v-else class="empty-state subtle">
        <FileQuestion class="empty-icon" :size="40" />
        <p class="empty-hint">该文档暂无题目内容</p>
      </div>
    </template>
  </div>
</template>

<style scoped>
.document-detail {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  overflow: hidden;
}

/* ===== 未选中空态 ===== */
.empty-state {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 48px 20px;
  text-align: center;
  color: var(--color-text-secondary);
}

.empty-state.subtle {
  padding: 32px 20px;
}

.empty-icon {
  color: var(--color-text-secondary);
  opacity: 0.4;
}

.empty-title {
  margin: 4px 0 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.empty-hint {
  margin: 0;
  font-size: 13px;
  color: var(--color-text-secondary);
}

/* ===== 头部 ===== */
.detail-header {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 16px 18px;
  border-bottom: 1px solid var(--color-border);
  background: var(--color-sidebar-bg);
  flex-shrink: 0;
}

.header-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.header-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.header-icon {
  flex-shrink: 0;
  color: var(--color-primary);
}

.header-name {
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}

.status-badge {
  flex-shrink: 0;
  font-size: 11px;
  padding: 2px 8px;
  border: 1px solid;
  border-radius: 999px;
  line-height: 1.4;
  white-space: nowrap;
}

.header-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--color-text-secondary);
  flex-wrap: wrap;
}

.meta-sep {
  color: var(--color-border);
}

.close-btn {
  flex-shrink: 0;
  width: 30px;
  height: 30px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-bg);
  color: var(--color-text-secondary);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: color 0.2s, border-color 0.2s, background 0.2s;
}

.close-btn:hover {
  color: var(--color-danger);
  border-color: var(--color-danger);
  background: var(--color-hover);
}

/* ===== 未就绪态 ===== */
.not-ready {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 48px 20px;
  text-align: center;
}

.not-ready-icon {
  color: var(--color-text-secondary);
}

.not-ready-icon.spinning {
  color: var(--color-primary, #409eff);
  animation: spin 1s linear infinite;
}

.not-ready-text {
  margin: 0;
  font-size: 13px;
  color: var(--color-text-secondary);
}

/* ===== 骨架屏 ===== */
.skeleton-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.skeleton-card {
  padding: 14px 16px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-bg);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.skeleton-line {
  height: 12px;
  border-radius: var(--radius-sm);
  background: var(--color-hover);
  animation: skeleton-pulse 1.5s ease-in-out infinite;
}

.skeleton-line.short {
  width: 30%;
}

.skeleton-line.long {
  width: 90%;
}

.skeleton-line.medium {
  width: 60%;
}

@keyframes skeleton-pulse {
  0%,
  100% {
    opacity: 0.6;
  }
  50% {
    opacity: 1;
  }
}

/* ===== 题目卡片列表(可滚动) ===== */
.chunk-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 16px;
  display: block;
}

/* 自定义滚动条(极细精致) */
.chunk-list::-webkit-scrollbar,
.skeleton-list::-webkit-scrollbar {
  width: 6px;
}

.chunk-list::-webkit-scrollbar-track,
.skeleton-list::-webkit-scrollbar-track {
  background: transparent;
}

.chunk-list::-webkit-scrollbar-thumb,
.skeleton-list::-webkit-scrollbar-thumb {
  background: rgba(144, 147, 153, 0.3);
  border-radius: 999px;
}

.chunk-list::-webkit-scrollbar-thumb:hover,
.skeleton-list::-webkit-scrollbar-thumb:hover {
  background: rgba(144, 147, 153, 0.5);
}

.chunk-list,
.skeleton-list {
  scrollbar-width: thin;
  scrollbar-color: rgba(144, 147, 153, 0.3) transparent;
}

.chunk-card {
  flex-shrink: 0;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #ffffff;
  margin-bottom: 12px;
  overflow: hidden;
  transition: all 0.2s;
}

.chunk-card:hover {
  border-color: var(--color-primary);
  background: var(--color-hover);
}

.chunk-card:last-child {
  margin-bottom: 0;
}

.chunk-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  cursor: pointer;
  user-select: none;
  transition: background 0.2s;
}

.chunk-header:hover {
  background: var(--color-hover);
}

.chunk-header-main {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 12px;
}

.chunk-header-side {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 8px;
}

.chunk-index {
  flex-shrink: 0;
  min-width: 28px;
  height: 28px;
  padding: 0 8px;
  border-radius: 4px;
  background: #409eff;
  color: #ffffff;
  font-size: 13px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: Consolas, Monaco, 'Courier New', monospace;
}

.chunk-question {
  flex: 1;
  min-width: 0;
  font-size: 15px;
  font-weight: 500;
  color: #1a1a1a !important;
  background: transparent !important;
  line-height: 1.5;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chunk-page {
  flex-shrink: 0;
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 4px;
  background: var(--color-sidebar-bg);
  color: var(--color-text-secondary);
  border: 1px solid var(--color-border);
  font-family: Consolas, Monaco, 'Courier New', monospace;
}

.toggle-btn {
  flex-shrink: 0;
  width: 28px;
  height: 28px;
  border: 1px solid var(--color-border);
  background: #ffffff;
  color: var(--color-text-secondary);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  transition: all 0.2s;
}

.toggle-btn:hover {
  color: var(--color-primary);
  border-color: var(--color-primary);
  background: var(--color-hover);
}

/* 答案区 */
.chunk-answer {
  padding: 14px 16px 16px 56px;
  border-top: 1px solid var(--color-border);
  background: var(--color-sidebar-bg);
}

.answer-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-secondary);
  margin-bottom: 8px;
  letter-spacing: 0.5px;
}

.answer-text {
  margin: 0;
  font-family: inherit;
  font-size: 14px;
  line-height: 1.7;
  color: #1a1a1a;
  white-space: pre-wrap;
  word-wrap: break-word;
  background: #ffffff;
  padding: 12px 14px;
  border-radius: 6px;
  border-left: 3px solid var(--color-primary);
}

/* ===== 动画 ===== */
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

/* ===== 移动端 ===== */
@media (max-width: 768px) {
  .detail-header {
    padding: 12px 14px;
  }

  .header-name {
    font-size: 14px;
  }

  .chunk-list {
    padding: 6px 8px;
    gap: 1px;
  }

  .chunk-header {
    padding: 8px 10px;
    gap: 8px;
  }

  .chunk-index {
    min-width: 22px;
    height: 22px;
    font-size: 11px;
  }

  .chunk-question {
    font-size: 13px;
  }

  /* 移动端答案区取消左侧缩进,节省横向空间 */
  .chunk-answer {
    padding: 10px;
  }
}
</style>
