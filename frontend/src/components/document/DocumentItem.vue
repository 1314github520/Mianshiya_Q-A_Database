<script setup lang="ts">
import { computed, ref } from 'vue'
import { FileText, Loader2, RefreshCw, Trash2 } from 'lucide-vue-next'
import { useDocumentStore } from '../../stores/document'
import { DOCUMENT_STATUS_MAP } from '../../config'
import { formatSize, formatTime } from '../../utils/format'
import type { Document } from '../../types'
import ConfirmDialog from '../common/ConfirmDialog.vue'

interface Props {
  document: Document
  /** 是否为当前选中文档(用于高亮显示) */
  selected?: boolean
}
const props = defineProps<Props>()

interface Emits {
  (e: 'reindex', id: string): void
  (e: 'delete', id: string): void
  (e: 'select', id: string): void
}
const emit = defineEmits<Emits>()

const documentStore = useDocumentStore()

/** 确认对话框引用 */
const confirmRef = ref<InstanceType<typeof ConfirmDialog> | null>(null)

/** 状态展示信息(标签 + 颜色),未知状态回退为灰色 */
const statusInfo = computed(() => {
  const info = DOCUMENT_STATUS_MAP[props.document.status]
  return info ?? { label: props.document.status, color: 'var(--color-text-secondary, #909399)' }
})

/** 是否正在重新索引(用于禁用按钮 + 显示 spinner) */
const isReindexing = computed(() => documentStore.reindexingId === props.document.id)

/** 文档是否处于处理中状态(后端正在解析/向量化/索引)
 * 后端产出状态:pending / processing / ready / failed,
 * 不存在 parsing 状态(类型定义 DocumentStatus 已对齐)
 */
const isProcessing = computed(() => {
  const s = props.document.status
  return s === 'processing' || s === 'pending'
})

/** 点击文档卡片主体:切换选中状态(点击操作按钮不触发) */
function onSelect(): void {
  emit('select', props.document.id)
}

function onReindex(): void {
  if (isReindexing.value) return
  emit('reindex', props.document.id)
}

async function onDelete(): Promise<void> {
  const ok = await confirmRef.value?.ask({
    title: '确认删除文档',
    message: `确认删除文档「${props.document.original_name}」?删除后不可恢复。`,
    confirmText: '删除',
    danger: true,
  })
  if (ok) {
    emit('delete', props.document.id)
  }
}
</script>

<template>
  <div
    class="document-item"
    :class="{ selected: selected }"
    role="button"
    tabindex="0"
    @click="onSelect"
    @keydown.enter.prevent="onSelect"
    @keydown.space.prevent="onSelect"
  >
    <div class="item-icon" :class="{ processing: isProcessing }">
      <Loader2 v-if="isProcessing" :size="22" class="spinning" />
      <FileText v-else :size="22" />
    </div>
    <div class="item-main">
      <div class="item-header">
        <span class="item-name" :title="document.original_name">{{ document.original_name }}</span>
        <span
          class="status-badge"
          :style="{ color: statusInfo.color, borderColor: statusInfo.color }"
        >
          {{ statusInfo.label }}
        </span>
      </div>
      <div class="item-meta">
        <span>{{ formatSize(document.size) }}</span>
        <span class="meta-sep">·</span>
        <span>{{ document.chunk_count }} 个分块</span>
        <span class="meta-sep">·</span>
        <span>{{ formatTime(document.created_at) }}</span>
      </div>
    </div>
    <div class="item-actions" @click.stop>
      <button
        class="action-btn"
        title="重新索引"
        :disabled="isReindexing"
        @click="onReindex"
      >
        <Loader2 v-if="isReindexing" :size="16" class="spinning" />
        <RefreshCw v-else :size="16" />
      </button>
      <button
        class="action-btn danger"
        title="删除"
        :disabled="isReindexing"
        @click="onDelete"
      >
        <Trash2 :size="16" />
      </button>
    </div>
    <ConfirmDialog ref="confirmRef" />
  </div>
</template>

<style scoped>
.document-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-bg);
  cursor: pointer;
  transition: border-color 0.2s, background 0.2s, box-shadow 0.2s;
  outline: none;
}

.document-item:hover {
  border-color: var(--color-primary);
  background: var(--color-user-bubble);
}

/* 选中态:左侧主色边框 + 浅色背景,凸显当前查看的文档 */
.document-item.selected {
  border-color: var(--color-primary);
  background: var(--color-user-bubble);
  box-shadow: inset 3px 0 0 var(--color-primary);
}

.document-item:focus-visible {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 2px var(--color-primary, #409eff);
}

.item-icon {
  flex-shrink: 0;
  width: 40px;
  height: 40px;
  border-radius: var(--radius-sm);
  background: var(--color-sidebar-bg);
  color: var(--color-primary);
  display: flex;
  align-items: center;
  justify-content: center;
}

/* 处理中状态:图标颜色变为强调色,提示正在后台处理 */
.item-icon.processing {
  color: var(--color-warning, #e6a23c);
  background: rgba(230, 162, 60, 0.1);
}

.item-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.item-header {
  display: flex;
  align-items: center;
  gap: 8px;
}

.item-name {
  font-size: 14px;
  font-weight: 500;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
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

.item-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.meta-sep {
  color: var(--color-border);
}

.item-actions {
  flex-shrink: 0;
  display: flex;
  gap: 6px;
  opacity: 0;
  transition: opacity 0.2s;
}

/* 选中态或 hover 时显示操作按钮,避免操作时还需先悬停 */
.document-item:hover .item-actions,
.document-item.selected .item-actions {
  opacity: 1;
}

.action-btn {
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

.action-btn:hover:not(:disabled) {
  color: var(--color-primary);
  border-color: var(--color-primary);
  background: var(--color-hover);
}

.action-btn.danger:hover:not(:disabled) {
  color: var(--color-danger);
  border-color: var(--color-danger);
}

.action-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* 重新索引 spinner 动画 */
.spinning {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
