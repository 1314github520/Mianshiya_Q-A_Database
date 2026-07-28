<script setup lang="ts">
import { FileText } from 'lucide-vue-next'
import DocumentItem from './DocumentItem.vue'
import type { Document } from '../../types'

interface Props {
  documents: Document[]
  loading: boolean
  /** 当前选中文档 id(用于高亮显示) */
  selectedId?: string | null
}
defineProps<Props>()

interface Emits {
  (e: 'reindex', id: string): void
  (e: 'delete', id: string): void
  (e: 'select', id: string): void
}
const emit = defineEmits<Emits>()

function onReindex(id: string): void {
  emit('reindex', id)
}

function onDelete(id: string): void {
  emit('delete', id)
}

function onSelect(id: string): void {
  emit('select', id)
}
</script>

<template>
  <div class="document-list">
    <!-- 加载骨架屏 -->
    <template v-if="loading">
      <div v-for="i in 3" :key="i" class="skeleton-item">
        <div class="skeleton-icon"></div>
        <div class="skeleton-main">
          <div class="skeleton-line long"></div>
          <div class="skeleton-line short"></div>
        </div>
      </div>
    </template>
    <!-- 空态 -->
    <div v-else-if="documents.length === 0" class="empty-state">
      <FileText class="empty-icon" :size="40" />
      <p class="empty-text">暂无文档,请上传</p>
    </div>
    <!-- 文档列表 -->
    <template v-else>
      <DocumentItem
        v-for="doc in documents"
        :key="doc.id"
        :document="doc"
        :selected="doc.id === selectedId"
        @reindex="onReindex"
        @delete="onDelete"
        @select="onSelect"
      />
    </template>
  </div>
</template>

<style scoped>
.document-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

/* ===== 骨架屏 ===== */
.skeleton-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-bg);
}

.skeleton-icon {
  flex-shrink: 0;
  width: 40px;
  height: 40px;
  border-radius: var(--radius-sm);
  background: var(--color-hover);
  animation: skeleton-pulse 1.5s ease-in-out infinite;
}

.skeleton-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.skeleton-line {
  height: 12px;
  border-radius: var(--radius-sm);
  background: var(--color-hover);
  animation: skeleton-pulse 1.5s ease-in-out infinite;
}

.skeleton-line.long {
  width: 50%;
}

.skeleton-line.short {
  width: 30%;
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

/* ===== 空态 ===== */
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 48px 20px;
  text-align: center;
}

.empty-icon {
  color: var(--color-text-secondary);
  opacity: 0.4;
}

.empty-text {
  font-size: 14px;
  color: var(--color-text-secondary);
}
</style>
