<script setup lang="ts">
/**
 * 练习完成态汇总
 * 展示总分 + AI 整体评语 + 每题回顾(分数柱 + 评语摘要)
 */
import { computed } from 'vue'
import { Award, Bot, CheckCircle2, Loader2, RefreshCw, Sparkles } from 'lucide-vue-next'
import { usePracticeStore } from '../../stores/practice'

const practiceStore = usePracticeStore()

/** 平均分 */
const average = computed(() => practiceStore.averageScore)

/** 整体评价 */
const overallGrade = computed(() => {
  const s = average.value
  if (s === null) return { label: '暂无评分', color: 'var(--color-text-secondary)' }
  if (s >= 90) return { label: '太棒了!', color: '#67c23a' }
  if (s >= 75) return { label: '表现不错', color: '#409eff' }
  if (s >= 60) return { label: '还需努力', color: '#e6a23c' }
  return { label: '继续加油', color: '#f56c6c' }
})

/** 分数对应颜色 */
function getScoreColor(score: number): string {
  if (score >= 90) return '#67c23a'
  if (score >= 75) return '#409eff'
  if (score >= 60) return '#e6a23c'
  return '#f56c6c'
}

/** 跳转到某道题回顾 */
function reviewQuestion(index: number): void {
  practiceStore.gotoQuestion(index)
  // store 没有单独 review 阶段,这里直接跳回 answering 态
  // 简化处理:通过 reset+模拟 后续可优化
}

/** 手动重新生成整体评语(强制覆盖服务端缓存) */
function regenerateSummary(): void {
  void practiceStore.generateSummary(true)
}

/** 简易 markdown 渲染:支持 ## 标题 / **加粗** / - 列表 / 段落 / 换行。
 *  与 LLM 评语 prompt 要求的 3 段格式对齐,不引入 markdown 解析库。 */
function renderInline(text: string): string {
  // 先转义 HTML 特殊字符,再把 **xxx** 替换为 <strong>
  const escaped = text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  return escaped.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
}

/** 把 markdown 文本拆为 { type, content } 块数组,供 v-for 渲染 */
const summaryBlocks = computed<
  Array<{ type: 'h2' | 'ul' | 'p'; content: string | string[] }>
>(() => {
  const md = practiceStore.summary
  if (!md) return []
  const lines = md.split('\n')
  const blocks: Array<{ type: 'h2' | 'ul' | 'p'; content: string | string[] }> = []
  let buf: string[] = []
  function flushParagraph() {
    if (buf.length === 0) return
    const text = buf.join(' ').trim()
    if (text) blocks.push({ type: 'p', content: text })
    buf = []
  }
  for (const raw of lines) {
    const line = raw.trimEnd()
    if (line.startsWith('## ')) {
      flushParagraph()
      blocks.push({ type: 'h2', content: line.slice(3).trim() })
    } else if (line.startsWith('- ')) {
      flushParagraph()
      // 把连续的 - 行合并为单个 ul(用数组存每行)
      const last = blocks[blocks.length - 1]
      if (last && last.type === 'ul') {
        ;(last.content as string[]).push(line.slice(2).trim())
      } else {
        blocks.push({ type: 'ul', content: [line.slice(2).trim()] })
      }
    } else if (line.trim() === '') {
      flushParagraph()
    } else {
      buf.push(line)
    }
  }
  flushParagraph()
  return blocks
})
</script>

<template>
  <div class="summary-view">
    <!-- 总分卡 -->
    <div class="summary-card">
      <div class="summary-header">
        <div class="trophy-wrap">
          <Award :size="40" />
        </div>
        <div class="summary-title-wrap">
          <h2 class="summary-title">练习完成!</h2>
          <p class="summary-subtitle">{{ practiceStore.documentName }}</p>
        </div>
        <div class="summary-stats">
          <div class="stat-main">
            <div class="stat-value" :style="{ color: overallGrade.color }">
              {{ average ?? '-' }}
            </div>
            <div class="stat-label">平均分</div>
          </div>
          <div class="stat-grade" :style="{ color: overallGrade.color }">
            {{ overallGrade.label }}
          </div>
        </div>
      </div>

      <!-- 总进度条 -->
      <div class="overall-progress">
        <div class="overall-progress-fill" :style="{ width: (practiceStore.progress * 100) + '%' }"></div>
      </div>
      <div class="overall-progress-text">
        已完成 {{ practiceStore.completedQuestions.length }} / {{ practiceStore.questions.length }} 道题
      </div>
    </div>

    <!-- AI 整体评语(由 LLM 基于逐题表现汇总,带 RAG 检索增强上下文) -->
    <div class="ai-summary-card">
      <div class="ai-summary-header">
        <div class="ai-summary-title-group">
          <Bot :size="18" />
          <span class="ai-summary-title">AI 整体评语</span>
        </div>
        <button
          v-if="practiceStore.summary && !practiceStore.summaryLoading"
          class="ai-summary-refresh"
          type="button"
          title="重新生成评语(强制覆盖)"
          aria-label="重新生成评语"
          @click="regenerateSummary"
        >
          <RefreshCw :size="14" />
          <span>重新生成</span>
        </button>
      </div>

      <!-- Loading 态:后端正在生成,显示 spinner + 提示 -->
      <div v-if="practiceStore.summaryLoading" class="ai-summary-loading">
        <Loader2 class="ai-spin" :size="20" />
        <span>正在分析你的表现并生成整体评语...</span>
      </div>

      <!-- Error 态:生成失败,允许重试 -->
      <div v-else-if="!practiceStore.summary && practiceStore.error" class="ai-summary-error">
        <span>{{ practiceStore.error }}</span>
        <button
          class="ai-summary-retry"
          type="button"
          @click="regenerateSummary"
        >
          <RefreshCw :size="14" />
          <span>重试</span>
        </button>
      </div>

      <!-- 初始态(尚未触发) -->
      <div v-else-if="!practiceStore.summary" class="ai-summary-empty">
        评语正在准备中...
      </div>

      <!-- 正常渲染 markdown 评语 -->
      <div v-else class="ai-summary-content">
        <template v-for="(block, i) in summaryBlocks" :key="i">
          <h2 v-if="block.type === 'h2'" class="ai-h2">{{ block.content }}</h2>
          <ul v-else-if="block.type === 'ul'" class="ai-ul">
            <li
              v-for="(item, j) in (block.content as string[])"
              :key="j"
              v-html="renderInline(item)"
            />
          </ul>
          <p v-else class="ai-p" v-html="renderInline(block.content as string)" />
        </template>
      </div>
    </div>

    <!-- 逐题回顾 -->
    <div class="review-section">
      <div class="section-title">
        <Sparkles :size="16" />
        <span>逐题回顾</span>
      </div>
      <div class="review-list">
        <div
          v-for="(q, idx) in practiceStore.questions"
          :key="q.id"
          class="review-item"
          @click="reviewQuestion(idx)"
        >
          <div class="review-rank">
            <CheckCircle2 class="review-check" :size="18" :style="{ color: q.score !== null ? getScoreColor(q.score) : 'var(--color-text-secondary)' }" />
            <span class="review-index">第 {{ q.question_index + 1 }} 题</span>
          </div>
          <div class="review-question">{{ q.question || '(无题目)' }}</div>
          <div class="review-score" :style="{ color: q.score !== null ? getScoreColor(q.score) : 'var(--color-text-secondary)' }">
            <span class="score-num">{{ q.score ?? '-' }}</span>
            <span class="score-unit">/100</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 操作按钮 -->
    <div class="action-row">
      <button class="action-btn primary" type="button" @click="practiceStore.reset()">
        <RefreshCw :size="16" />
        <span>再来一次</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.summary-view {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 20px;
  padding-bottom: 24px;
}

/* ===== 总分卡 ===== */
.summary-card {
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: 12px;
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.06);
}

.summary-header {
  display: flex;
  align-items: center;
  gap: 16px;
}

.trophy-wrap {
  width: 64px;
  height: 64px;
  border-radius: 16px;
  background: linear-gradient(135deg, #f9a825 0%, #f57f17 100%);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 4px 16px rgba(249, 168, 37, 0.4);
}

.summary-title-wrap {
  flex: 1;
  min-width: 0;
}

.summary-title {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.summary-subtitle {
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--color-text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.summary-stats {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
}

.stat-main {
  text-align: right;
}

.stat-value {
  font-size: 32px;
  font-weight: 700;
  line-height: 1;
  font-family: Consolas, Monaco, 'Courier New', monospace;
}

.stat-label {
  font-size: 12px;
  color: var(--color-text-secondary);
  margin-top: 4px;
}

.stat-grade {
  font-size: 14px;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--color-user-bubble);
  border: 1px solid currentColor;
}

.overall-progress {
  height: 8px;
  background: var(--color-hover);
  border-radius: 999px;
  overflow: hidden;
}

.overall-progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #409eff 0%, #67c23a 100%);
  border-radius: 999px;
  transition: width 0.5s ease;
}

.overall-progress-text {
  font-size: 12px;
  color: var(--color-text-secondary);
  text-align: center;
}

/* ===== AI 整体评语卡片 ===== */
.ai-summary-card {
  background: linear-gradient(135deg, var(--color-bg) 0%, var(--color-user-bubble) 100%);
  border: 1px solid var(--color-border);
  border-radius: 12px;
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.06);
}

.ai-summary-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.ai-summary-title-group {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--color-primary);
  font-weight: 600;
}

.ai-summary-title {
  font-size: 15px;
  color: var(--color-text-primary);
}

.ai-summary-refresh {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  font-size: 12px;
  color: var(--color-text-secondary);
  background: transparent;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s;
  font-family: inherit;
}

.ai-summary-refresh:hover {
  color: var(--color-primary);
  border-color: var(--color-primary);
  background: var(--color-hover);
}

.ai-summary-loading,
.ai-summary-empty,
.ai-summary-error {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--color-text-secondary);
  padding: 8px 0;
}

.ai-spin {
  animation: ai-spin 1s linear infinite;
}

@keyframes ai-spin {
  to {
    transform: rotate(360deg);
  }
}

.ai-summary-error {
  color: var(--color-danger, #f56c6c);
  justify-content: space-between;
}

.ai-summary-retry {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  font-size: 12px;
  color: var(--color-danger, #f56c6c);
  background: transparent;
  border: 1px solid var(--color-danger, #f56c6c);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s;
  font-family: inherit;
}

.ai-summary-retry:hover {
  background: var(--color-danger, #f56c6c);
  color: #fff;
}

.ai-summary-content {
  display: flex;
  flex-direction: column;
  gap: 10px;
  font-size: 14px;
  line-height: 1.7;
  color: var(--color-text-primary);
}

.ai-h2 {
  margin: 8px 0 0;
  font-size: 14px;
  font-weight: 600;
  color: var(--color-primary);
  border-left: 3px solid var(--color-primary);
  padding-left: 8px;
}

.ai-ul {
  margin: 4px 0;
  padding-left: 20px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.ai-ul li {
  font-size: 14px;
  line-height: 1.6;
}

.ai-p {
  margin: 0;
  text-indent: 0;
}

/* ===== 回顾列表 ===== */
.review-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.section-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.section-title svg {
  color: var(--color-primary);
}

.review-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.review-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.15s;
}

.review-item:hover {
  border-color: var(--color-primary);
  background: var(--color-hover);
}

.review-rank {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  min-width: 100px;
}

.review-check {
  flex-shrink: 0;
}

.review-index {
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text-secondary);
}

.review-question {
  flex: 1;
  min-width: 0;
  font-size: 13px;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.review-score {
  flex-shrink: 0;
  display: flex;
  align-items: baseline;
  gap: 2px;
  font-family: Consolas, Monaco, 'Courier New', monospace;
}

.score-num {
  font-size: 20px;
  font-weight: 700;
}

.score-unit {
  font-size: 12px;
  opacity: 0.6;
}

/* ===== 操作按钮 ===== */
.action-row {
  display: flex;
  justify-content: center;
  gap: 12px;
  padding-top: 8px;
}

.action-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 10px 20px;
  font-size: 14px;
  font-weight: 600;
  border: none;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.2s;
  font-family: inherit;
}

.action-btn.primary {
  color: #fff;
  background: linear-gradient(135deg, #409eff 0%, #3a8ee6 100%);
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.3);
}

.action-btn.primary:hover {
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(64, 158, 255, 0.4);
}
</style>
