<script setup lang="ts">
/**
 * 单题作答卡
 *
 * 流程:
 * - 展示当前题(question + 可选展示参考答案折叠)
 * - 文本域输入用户答案
 * - 点击「提交评估」→ 触发 store.submitCurrentAnswer
 * - 评估完成后展示分数 + 评语,自动进入下一题
 *
 * 设计:评估使用纯算法(embedding + 关键词),200-700ms 内完成,
 * 因此不显示 loading 遮罩,提交后按钮 disable 直至返回结果。
 */
import { computed, ref, watch } from 'vue'
import { BookOpen, ChevronDown, ChevronRight, Send } from 'lucide-vue-next'
import { usePracticeStore } from '../../stores/practice'

const practiceStore = usePracticeStore()

/** 文本域内容(双向绑定) */
const userAnswer = ref('')
/** 参考答案是否展开 */
const showReference = ref(false)

/** 当前题(响应式) */
const currentQ = computed(() => practiceStore.currentQuestion)

/** 是否已提交(已有 score) */
const isScored = computed(() => currentQ.value?.score !== null)

/** 是否正在评估(只用于禁用按钮/文本域,不显示遮罩) */
const isSubmitting = computed(() => practiceStore.stage === 'submitting')

/** 分数对应的颜色 */
const scoreColor = computed(() => {
  const s = currentQ.value?.score
  if (s === null || s === undefined) return 'var(--color-text-secondary)'
  if (s >= 90) return '#67c23a'
  if (s >= 75) return '#409eff'
  if (s >= 60) return '#e6a23c'
  return '#f56c6c'
})

/** 分数等级 */
const scoreGrade = computed(() => {
  const s = currentQ.value?.score
  if (s === null || s === undefined) return ''
  if (s >= 90) return '优秀'
  if (s >= 75) return '良好'
  if (s >= 60) return '及格'
  return '需改进'
})

/** 当切换到不同题目时,重置文本域(优先用 store 里的 user_answer) */
watch(
  () => practiceStore.currentIndex,
  () => {
    const q = currentQ.value
    userAnswer.value = q?.user_answer ?? ''
  },
  { immediate: true },
)

/** 提交答案 */
async function handleSubmit(): Promise<void> {
  if (!userAnswer.value.trim()) return
  if (isSubmitting.value || isScored.value) return
  try {
    await practiceStore.submitCurrentAnswer(userAnswer.value)
  } catch {
    // 错误由 store 处理
  }
}
</script>

<template>
  <div v-if="currentQ" class="question-card">
    <!-- 题目头部:序号 + 题干 -->
    <div class="card-header">
      <div class="index-badge">
        {{ currentQ.question_index + 1 }}
      </div>
      <div class="question-body">
        <div class="question-label">题目</div>
        <div class="question-text">{{ currentQ.question || '(无题目)' }}</div>
      </div>
    </div>

    <!-- 参考答案折叠区(可选展开) -->
    <button
      class="reference-toggle"
      type="button"
      @click="showReference = !showReference"
    >
      <component :is="showReference ? ChevronDown : ChevronRight" :size="14" />
      <BookOpen :size="14" />
      <span>{{ showReference ? '收起参考答案' : '查看参考答案' }}</span>
    </button>
    <div v-if="showReference" class="reference-panel">
      <pre class="reference-text">{{ currentQ.reference_answer || '(本题无参考答案)' }}</pre>
    </div>

    <!-- 答案输入区(已评估后只读展示) -->
    <div class="answer-section">
      <label class="answer-label">你的答案</label>
      <textarea
        v-if="!isScored"
        v-model="userAnswer"
        class="answer-textarea"
        placeholder="请输入你的答案..."
        rows="6"
        :disabled="isSubmitting"
        @keydown.ctrl.enter.prevent="handleSubmit"
      />
      <pre v-else class="answer-display">{{ currentQ.user_answer || '(未作答)' }}</pre>

      <!-- 提交按钮(评估中时按钮内已显示 spinner,不再展示) -->
      <div v-if="!isScored" class="submit-row">
        <span class="hint">提示:Ctrl + Enter 快捷提交</span>
        <button
          class="submit-btn"
          type="button"
          :disabled="!userAnswer.trim() || isSubmitting"
          @click="handleSubmit"
        >
          <Send :size="16" />
          <span>提交评估</span>
        </button>
      </div>
    </div>

    <!-- 评分结果区(已评估时展示) -->
    <div v-if="isScored" class="score-section">
      <div class="score-header">
        <div class="score-circle" :style="{ color: scoreColor, borderColor: scoreColor }">
          <div class="score-value">{{ currentQ.score }}</div>
          <div class="score-unit">/100</div>
        </div>
        <div class="score-meta">
          <div class="score-grade" :style="{ color: scoreColor }">{{ scoreGrade }}</div>
          <div class="score-time">评估完成于 {{ currentQ.completed_at?.slice(11, 16) }}</div>
        </div>
      </div>
      <div class="feedback-section">
        <div class="feedback-label">AI 评语</div>
        <div class="feedback-text">{{ currentQ.feedback }}</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.question-card {
  flex: 1;
  min-height: 0;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: 12px;
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.04);
  overflow-y: auto;
}

/* ===== 题目头部 ===== */
.card-header {
  display: flex;
  gap: 16px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border);
}

.index-badge {
  flex-shrink: 0;
  width: 40px;
  height: 40px;
  border-radius: 8px;
  background: linear-gradient(135deg, #409eff 0%, #3a8ee6 100%);
  color: #fff;
  font-size: 18px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: Consolas, Monaco, 'Courier New', monospace;
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.35);
}

.question-body {
  flex: 1;
  min-width: 0;
}

.question-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-secondary);
  margin-bottom: 4px;
  letter-spacing: 0.5px;
  text-transform: uppercase;
}

.question-text {
  font-size: 16px;
  line-height: 1.6;
  color: var(--color-text-primary);
  font-weight: 500;
  word-wrap: break-word;
}

/* ===== 参考答案折叠 ===== */
.reference-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  font-size: 12px;
  color: var(--color-text-secondary);
  background: var(--color-sidebar-bg);
  border: 1px solid var(--color-border);
  border-radius: 6px;
  cursor: pointer;
  align-self: flex-start;
  transition: all 0.15s;
}

.reference-toggle:hover {
  color: var(--color-primary);
  border-color: var(--color-primary);
}

.reference-panel {
  background: var(--color-sidebar-bg);
  border: 1px solid var(--color-border);
  border-radius: 8px;
  padding: 12px 14px;
  border-left: 3px solid var(--color-primary);
}

.reference-text {
  margin: 0;
  font-family: inherit;
  font-size: 13px;
  line-height: 1.7;
  color: var(--color-text-primary);
  white-space: pre-wrap;
  word-wrap: break-word;
}

/* ===== 答案输入区 ===== */
.answer-section {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.answer-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.answer-textarea {
  width: 100%;
  padding: 14px 16px;
  font-family: inherit;
  font-size: 14px;
  line-height: 1.7;
  color: var(--color-text-primary);
  background: var(--color-bg);
  border: 1.5px solid var(--color-border);
  border-radius: 8px;
  resize: vertical;
  min-height: 120px;
  outline: none;
  transition: border-color 0.2s;
}

.answer-textarea:focus {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px rgba(64, 158, 255, 0.1);
}

.answer-textarea:disabled {
  background: var(--color-hover);
  cursor: not-allowed;
}

.answer-display {
  margin: 0;
  padding: 14px 16px;
  font-family: inherit;
  font-size: 14px;
  line-height: 1.7;
  color: var(--color-text-primary);
  background: var(--color-sidebar-bg);
  border: 1px solid var(--color-border);
  border-radius: 8px;
  white-space: pre-wrap;
  word-wrap: break-word;
}

.submit-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.hint {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.submit-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 10px 20px;
  font-size: 14px;
  font-weight: 600;
  color: #fff;
  background: linear-gradient(135deg, #409eff 0%, #3a8ee6 100%);
  border: none;
  border-radius: 6px;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.3);
  transition: all 0.2s;
}

.submit-btn:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(64, 158, 255, 0.4);
}

.submit-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  box-shadow: none;
}

/* ===== 评分结果 ===== */
.score-section {
  padding: 20px;
  background: var(--color-sidebar-bg);
  border: 1px solid var(--color-border);
  border-radius: 10px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.score-header {
  display: flex;
  align-items: center;
  gap: 16px;
}

.score-circle {
  flex-shrink: 0;
  width: 80px;
  height: 80px;
  border: 3px solid;
  border-radius: 50%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  background: var(--color-bg);
}

.score-value {
  font-size: 28px;
  font-weight: 700;
  line-height: 1;
}

.score-unit {
  font-size: 11px;
  opacity: 0.6;
  margin-top: 2px;
}

.score-meta {
  flex: 1;
  min-width: 0;
}

.score-grade {
  font-size: 18px;
  font-weight: 600;
  margin-bottom: 4px;
}

.score-time {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.feedback-section {
  border-top: 1px dashed var(--color-border);
  padding-top: 12px;
}

.feedback-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-secondary);
  margin-bottom: 8px;
  letter-spacing: 0.5px;
  text-transform: uppercase;
}

.feedback-text {
  font-size: 14px;
  line-height: 1.75;
  color: var(--color-text-primary);
  white-space: pre-wrap;
  word-wrap: break-word;
}
</style>
