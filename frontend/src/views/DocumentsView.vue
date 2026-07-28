<script setup lang="ts">
import { onMounted, ref } from 'vue'
import AppLayout from '../components/AppLayout.vue'
import { useDocumentStore } from '../stores/document'
import DocumentUploader from '../components/document/DocumentUploader.vue'
import DocumentList from '../components/document/DocumentList.vue'
import DocumentDetail from '../components/document/DocumentDetail.vue'

const documentStore = useDocumentStore()

// 移动端默认折叠
const sidebarCollapsed = ref(typeof window !== 'undefined' && window.innerWidth <= 768)

function toggleSidebar() {
  sidebarCollapsed.value = !sidebarCollapsed.value
}

onMounted(() => {
  documentStore.fetchDocuments()
})

/** 文档上传成功回调(store 已自动刷新列表) */
function handleUploaded(): void {
  // store.uploadDocument 内部已调用 fetchDocuments,无需重复操作
}

/** 文档上传错误回调(错误已由 store 记录并展示) */
function handleError(_message: string): void {
  // 错误信息已写入 documentStore.error,页面错误条会展示
}

/** 重新索引文档 */
function handleReindex(id: string): void {
  documentStore.reindexDocument(id)
}

/** 删除文档 */
function handleDelete(id: string): void {
  documentStore.deleteDocument(id)
}

/** 点击文档项:切换选中状态,右侧面板加载/清空内容 */
function handleSelect(id: string): void {
  void documentStore.selectDocument(id)
}
</script>

<template>
  <AppLayout
    :initial-collapsed="sidebarCollapsed"
    @update:collapsed="sidebarCollapsed = $event"
  >
    <div class="documents-view">
      <!-- 移动端顶部栏(仅 ≤768px 显示) -->
      <div class="mobile-header">
        <button
          class="mobile-menu-btn"
          type="button"
          title="打开侧边栏"
          aria-label="打开侧边栏"
          @click="toggleSidebar"
        >
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path
              d="M4 6h16v2H4V6zm0 5h16v2H4v-2zm0 5h16v2H4v-2z"
              fill="currentColor"
            />
          </svg>
        </button>
        <span class="mobile-title">文档管理</span>
      </div>

      <!-- 左右双栏布局:左侧文档列表 + 右侧文档详情(仅选中时显示) -->
      <div class="documents-grid" :class="{ 'detail-open': !!documentStore.selectedId }">
        <!-- 左栏:标题 + 上传 + 错误条 + 文档列表 -->
        <section class="left-pane">
          <div class="pane-header">
            <div class="pane-title-group">
              <h1 class="page-title">文档管理</h1>
              <p class="page-hint">点击文档以在右侧查看题目内容</p>
            </div>
          </div>
          <DocumentUploader @uploaded="handleUploaded" @error="handleError" />
          <div v-if="documentStore.error" class="error-bar">{{ documentStore.error }}</div>
          <div class="list-scroll">
            <DocumentList
              :documents="documentStore.documents"
              :loading="documentStore.loading"
              :selected-id="documentStore.selectedId"
              @reindex="handleReindex"
              @delete="handleDelete"
              @select="handleSelect"
            />
          </div>
        </section>

        <!-- 右栏:文档详情(题目列表),仅选中时渲染 -->
        <section v-if="documentStore.selectedId" class="right-pane">
          <DocumentDetail />
        </section>
      </div>
    </div>
  </AppLayout>
</template>

<style scoped>
.documents-view {
  flex: 1 1 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  padding: 24px;
  gap: 16px;
  overflow: hidden;
}

/* ===== 左右双栏布局 ===== */
.documents-grid {
  flex: 1;
  min-height: 0;
  display: flex;
  gap: 16px;
  overflow: hidden;
}

/* 未选中详情时:左栏占满全宽 */
.documents-grid:not(.detail-open) .left-pane {
  max-width: none;
  width: 100%;
  align-items: center;
}

.documents-grid:not(.detail-open) .pane-header,
.documents-grid:not(.detail-open) .list-scroll,
.documents-grid:not(.detail-open) .document-uploader,
.documents-grid:not(.detail-open) .error-bar {
  width: 100%;
  max-width: 1100px;
}

/* 选中详情时:左栏固定宽度,右栏占剩余空间 */
.documents-grid.detail-open .left-pane {
  width: 420px;
  flex-shrink: 0;
}

.documents-grid.detail-open .right-pane {
  flex: 1;
  min-width: 0;
}

/* ===== 左栏 ===== */
.left-pane {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: 0;
  width: 100%;
  transition: width 0.3s ease;
  overflow: hidden;
}

.pane-header {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.pane-title-group {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.page-title {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.page-hint {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.list-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding-right: 4px;
}

/* ===== 右栏 ===== */
.right-pane {
  flex: 1;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  animation: slideIn 0.25s ease;
}

@keyframes slideIn {
  from {
    opacity: 0;
    transform: translateX(12px);
  }
  to {
    opacity: 1;
    transform: translateX(0);
  }
}

.error-bar {
  padding: 10px 14px;
  border-radius: var(--radius-md);
  background: #fef0f0;
  border: 1px solid #f56c6c;
  color: #f56c6c;
  font-size: 13px;
  flex-shrink: 0;
}

/* ===== 自定义滚动条(极细精致) ===== */
.list-scroll::-webkit-scrollbar,
.right-pane ::-webkit-scrollbar {
  width: 4px;
}

.list-scroll::-webkit-scrollbar-track,
.right-pane ::-webkit-scrollbar-track {
  background: transparent;
}

.list-scroll::-webkit-scrollbar-thumb,
.right-pane ::-webkit-scrollbar-thumb {
  background: rgba(144, 147, 153, 0.2);
  border-radius: 999px;
}

.list-scroll::-webkit-scrollbar-thumb:hover,
.right-pane ::-webkit-scrollbar-thumb:hover {
  background: rgba(144, 147, 153, 0.45);
}

/* Firefox 滚动条 */
.list-scroll,
.right-pane {
  scrollbar-width: thin;
  scrollbar-color: rgba(144, 147, 153, 0.2) transparent;
}

/* ===== 移动端顶部栏(仅 ≤768px 显示) ===== */
.mobile-header {
  display: none;
}

@media (max-width: 768px) {
  .mobile-header {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 12px;
    border-bottom: 1px solid var(--color-border);
    background: var(--color-bg);
    flex-shrink: 0;
  }

  .mobile-menu-btn {
    width: 34px;
    height: 34px;
    border: 1px solid var(--color-border);
    background: var(--color-bg);
    color: var(--color-text-secondary);
    border-radius: var(--radius-sm);
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  .mobile-title {
    font-size: 16px;
    font-weight: 600;
    color: var(--color-text-primary);
  }

  /* 移动端隐藏桌面端标题与提示 */
  .pane-header {
    display: none;
  }

  .documents-view {
    padding: 0;
  }

  /* 移动端:改为上下单列布局,右侧详情堆叠在列表下方 */
  .documents-grid,
  .documents-grid.detail-open {
    flex-direction: column;
    overflow-y: auto;
  }

  .documents-grid:not(.detail-open) .left-pane,
  .documents-grid.detail-open .left-pane {
    width: 100%;
    max-width: none;
    align-items: stretch;
  }

  .left-pane,
  .right-pane {
    overflow: visible;
  }

  /* 移动端右栏给一个最小高度,避免内容为空时折叠 */
  .right-pane {
    min-height: 320px;
  }

  .list-scroll {
    overflow: visible;
  }
}
</style>
