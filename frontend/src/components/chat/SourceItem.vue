<script setup lang="ts">
import { ref } from 'vue'
import { FileText, ChevronDown, ChevronUp } from 'lucide-vue-next'
import type { Source } from '../../types'

interface Props {
  source: Source
}
const props = defineProps<Props>()

/** 是否展开原文片段 */
const expanded = ref(false)

/** 检索方法对应的标签颜色:dense 蓝色 / sparse 绿色 / hybrid 紫色 */
const methodColorMap: Record<Source['retrieval_method'], string> = {
  dense: '#409eff',
  sparse: '#67c23a',
  hybrid: '#9c27b0',
}

/** 检索方法的中文标签 */
const methodLabelMap: Record<Source['retrieval_method'], string> = {
  dense: '稠密',
  sparse: '稀疏',
  hybrid: '混合',
}

/** 将 0~1 的分数格式化为百分比字符串(保留 0 位小数) */
function getScorePercent(score: number): string {
  return `${Math.round(score * 100)}%`
}

/** 切换原文展开状态 */
function toggleExpand(): void {
  expanded.value = !expanded.value
}
</script>

<template>
  <div class="source-item" :class="{ expanded }">
    <div class="source-header" @click="toggleExpand">
      <FileText class="source-icon" :size="14" />
      <span class="doc-name" :title="source.doc_name">{{ source.doc_name }}</span>
      <span class="source-meta">
        <span v-if="source.page > 0" class="meta-page">第 {{ source.page }} 页</span>
        <span class="meta-score">{{ getScorePercent(source.score) }}</span>
        <span
          class="method-tag"
          :style="{
            color: methodColorMap[source.retrieval_method],
            borderColor: methodColorMap[source.retrieval_method],
          }"
        >
          {{ methodLabelMap[source.retrieval_method] }}
        </span>
      </span>
      <ChevronDown v-if="!expanded" class="chevron" :size="14" />
      <ChevronUp v-else class="chevron" :size="14" />
    </div>
    <div v-if="expanded" class="source-text">
      {{ source.chunk_text }}
    </div>
  </div>
</template>

<style scoped>
.source-item {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-sidebar-bg);
  overflow: hidden;
  transition: border-color 0.2s;
}

.source-item:hover {
  border-color: var(--color-primary);
}

.source-item.expanded {
  border-color: var(--color-primary);
}

.source-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  cursor: pointer;
  font-size: 13px;
  color: var(--color-text-secondary);
  transition: background 0.15s;
}

.source-header:hover {
  background: var(--color-hover);
}

.source-icon {
  flex-shrink: 0;
  color: var(--color-text-secondary);
}

.doc-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-primary);
  font-weight: 500;
}

.source-meta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.meta-page,
.meta-score {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.meta-score {
  font-variant-numeric: tabular-nums;
}

.method-tag {
  display: inline-block;
  padding: 1px 6px;
  font-size: 11px;
  border: 1px solid;
  border-radius: var(--radius-sm);
  line-height: 1.4;
}

.chevron {
  flex-shrink: 0;
  color: var(--color-text-secondary);
}

.source-text {
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--color-text-primary);
  white-space: pre-wrap;
  word-wrap: break-word;
  border-top: 1px solid var(--color-border);
  background: var(--color-bg);
}
</style>
