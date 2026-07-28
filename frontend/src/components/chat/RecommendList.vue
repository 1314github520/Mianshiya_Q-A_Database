<script setup lang="ts">
import type { RecommendQuestion } from '../../types'

defineProps<{ questions: RecommendQuestion[] }>()

/** 将相似度分数转为百分比显示 */
function getScorePercent(score: number): string {
  return `${Math.round(score * 100)}%`
}
</script>

<template>
  <div v-if="questions.length > 0" class="recommend-list">
    <div class="recommend-header">
      <span class="header-icon">💡</span>
      <span class="header-title">推荐相似题目 ({{ questions.length }})</span>
    </div>
    <div class="recommend-body">
      <div
        v-for="(q, idx) in questions"
        :key="q.doc_id + '-' + idx"
        class="recommend-item"
      >
        <div class="item-header">
          <span class="item-index">Q{{ idx + 1 }}</span>
          <span class="item-question">{{ q.question }}</span>
          <span class="item-meta">
            <span class="meta-score" :title="'相似度'">{{ getScorePercent(q.score) }}</span>
          </span>
        </div>
      </div>
    </div>
  </div>
  <!-- 检索结果为空时的提示 -->
  <div v-else class="recommend-empty">
    <span class="empty-icon">🔍</span>
    <span class="empty-text">暂无相似的题目</span>
  </div>
</template>

<style scoped>
.recommend-list {
  margin-top: 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--color-bg);
}

/* 空结果提示 */
.recommend-empty {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 10px 14px;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-md);
  font-size: 13px;
  color: var(--color-text-secondary);
}

.empty-icon {
  font-size: 14px;
}

.recommend-header {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  background: var(--color-hover);
  border-bottom: 1px solid var(--color-border);
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.header-icon {
  font-size: 14px;
}

.recommend-body {
  max-height: 400px;
  overflow-y: auto;
}

.recommend-item {
  border-bottom: 1px solid var(--color-border);
}

.recommend-item:last-child {
  border-bottom: none;
}

.item-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
}

.item-header:hover {
  background: var(--color-hover);
}

.item-index {
  flex-shrink: 0;
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary);
  background: var(--color-hover);
  padding: 2px 6px;
  border-radius: var(--radius-sm);
}

.item-question {
  flex: 1;
  font-size: 13px;
  color: var(--color-text-primary);
  line-height: 1.5;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.item-meta {
  display: flex;
  gap: 6px;
  flex-shrink: 0;
}

.meta-score {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-primary);
  background: rgba(var(--color-primary-rgb, 59, 130, 246), 0.1);
  padding: 2px 6px;
  border-radius: var(--radius-sm);
}

/* 移动端适配 */
@media (max-width: 768px) {
  .item-question {
    white-space: normal;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
  }

  .item-meta {
    flex-direction: column;
    gap: 2px;
  }
}
</style>
