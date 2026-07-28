<script setup lang="ts">
/**
 * 练习评估页面
 *
 * 流程:
 * 1. 进入页面 → 若 store 处于 idle 态,显示文档选择 + 开始按钮
 * 2. 用户选择文档、设置抽题数、点击开始 → store.startPractice → 后端 /start
 * 3. 抽取完成后,展示当前题(question + 答案输入区)
 * 4. 用户提交答案 → store.submitCurrentAnswer → 后端 /submit → LLM 评估
 * 5. 评估完成后自动推进下一题;全部完成后切到"完成态"展示汇总评分
 *
 * UI 组件:
 * - DocumentSelector: 文档选择器(列出所有 ready 文档)
 * - QuestionCard: 单题作答卡(展示题目、textarea、提交按钮)
 * - ScoreResult: 单题评分结果(分数 + 评语)
 * - SessionSummary: 会话完成态(平均分 + 每题回顾)
 */
import { computed, onMounted } from "vue";
import { useRouter } from "vue-router";
import {
  ArrowLeft,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  GraduationCap,
  Loader2,
  RefreshCw,
  XCircle,
} from "lucide-vue-next";
import AppLayout from "../components/AppLayout.vue";
import { useChatStore } from "../stores/chat";
import { useDocumentStore } from "../stores/document";
import { usePracticeStore } from "../stores/practice";
import DocumentSelector from "../components/practice/DocumentSelector.vue";
import QuestionCard from "../components/practice/QuestionCard.vue";
import SessionSummary from "../components/practice/SessionSummary.vue";

const router = useRouter();
const chatStore = useChatStore();
const documentStore = useDocumentStore();
const practiceStore = usePracticeStore();

/** 当前题序号(1-based,展示用) */
const currentIndexDisplay = computed(() => practiceStore.currentIndex + 1);

/** 状态机对应的友好文案 */
const stageText = computed(() => {
  switch (practiceStore.stage) {
    case "idle":
      return "准备开始";
    case "starting":
      return "正在抽取题目...";
    case "answering":
      return `第 ${currentIndexDisplay.value} / ${practiceStore.questions.length} 题`;
    case "submitting":
      return "正在评估答案...";
    case "done":
      return "练习完成";
    default:
      return "";
  }
});

/**
 * 退出问答:已完成的练习保留历史(只 reset),未完成的练习作废(后端删除 + reset)
 * 覆盖"再来一次"与"退出问答"两个按钮:用户主动离开答题态都视为放弃未完成会话
 */
function handleRestart(): void {
  if (practiceStore.stage === "done") {
    // 已完成:保留成绩到历史,只清前端
    practiceStore.reset();
  } else {
    // 未完成:后端删除该次会话,不留痕
    void practiceStore.discardCurrent();
  }
}

/** 返回文档管理页(主动离开,未完成会话一律作废) */
function handleBack(): void {
  void (async () => {
    await practiceStore.discardCurrent();
    await router.push("/documents");
  })();
}

/** 跳转到上一题(已答过的题可回顾) */
function handlePrev(): void {
  if (practiceStore.currentIndex > 0) {
    practiceStore.gotoQuestion(practiceStore.currentIndex - 1);
  }
}

/** 跳转到下一题 */
function handleNext(): void {
  if (practiceStore.currentIndex < practiceStore.questions.length - 1) {
    practiceStore.gotoQuestion(practiceStore.currentIndex + 1);
  }
}

onMounted(async () => {
  // 同步对话模型与深度思考开关到 practice store
  practiceStore.syncModel(chatStore.currentModel, chatStore.thinking);
  // 加载文档列表(供选择)
  if (documentStore.documents.length === 0) {
    await documentStore.fetchDocuments();
  }
  // 若已存在会话(刷新页面),保持状态;否则保持 idle
});
</script>

<template>
  <AppLayout>
    <div class="practice-view">
      <!-- 顶部导航条 -->
      <div class="practice-header">
        <button class="back-btn" type="button" @click="handleBack">
          <ArrowLeft :size="16" />
          <span>返回文档</span>
        </button>
        <div class="header-center">
          <GraduationCap :size="20" class="header-icon" />
          <h1 class="page-title">练习评估</h1>
        </div>
        <div class="header-right">
          <span v-if="practiceStore.stage !== 'idle'" class="stage-badge">
            {{ stageText }}
          </span>
          <button
            v-if="practiceStore.stage === 'done'"
            class="restart-btn"
            type="button"
            @click="handleRestart"
          >
            <RefreshCw :size="14" />
            <span>再来一次</span>
          </button>
        </div>
      </div>

      <!-- 全局错误条 -->
      <div v-if="practiceStore.error" class="error-bar">
        <XCircle :size="16" />
        <span>{{ practiceStore.error }}</span>
      </div>

      <!-- 阶段一:idle - 选择文档开始练习 -->
      <DocumentSelector v-if="practiceStore.stage === 'idle'" />

      <!-- 阶段二:starting - 加载中 -->
      <div v-else-if="practiceStore.stage === 'starting'" class="loading-state">
        <Loader2 class="spinner" :size="40" />
        <p class="loading-text">正在随机抽取题目...</p>
      </div>

      <!-- 阶段三:answering / submitting - 答题与评估 -->
      <div
        v-else-if="
          practiceStore.stage === 'answering' ||
          practiceStore.stage === 'submitting'
        "
        class="quiz-stage"
      >
        <!-- 进度条 -->
        <div class="progress-row">
          <div class="progress-track">
            <div
              class="progress-fill"
              :style="{ width: practiceStore.progress * 100 + '%' }"
            ></div>
          </div>
          <div class="progress-text">
            已完成 {{ practiceStore.completedQuestions.length }} /
            {{ practiceStore.questions.length }}
          </div>
        </div>

        <!-- 题目导航(已答过的题可点击回顾) -->
        <div class="question-nav">
          <button
            class="nav-btn"
            type="button"
            :disabled="practiceStore.currentIndex === 0"
            @click="handlePrev"
          >
            <ChevronLeft :size="16" />
            <span>上一题</span>
          </button>
          <div class="nav-pills">
            <button
              v-for="(q, idx) in practiceStore.questions"
              :key="q.id"
              class="nav-pill"
              :class="{
                active: idx === practiceStore.currentIndex,
                scored: q.score !== null,
              }"
              type="button"
              :title="`第 ${idx + 1} 题${q.score !== null ? ` - ${q.score} 分` : ''}`"
              @click="practiceStore.gotoQuestion(idx)"
            >
              <CheckCircle2 v-if="q.score !== null" :size="12" />
              <span v-else>{{ idx + 1 }}</span>
            </button>
          </div>
          <button
            class="nav-btn"
            type="button"
            :disabled="
              practiceStore.currentIndex === practiceStore.questions.length - 1
            "
            @click="handleNext"
          >
            <span>下一题</span>
            <ChevronRight :size="16" />
          </button>
        </div>

        <!-- 当前题卡片 -->
        <QuestionCard v-if="practiceStore.currentQuestion" />

        <!-- 底部操作:退出问答按钮 -->
        <div class="quiz-footer">
          <button class="restart-link" type="button" @click="handleRestart">
            <RefreshCw :size="14" />
            <span>退出问答</span>
          </button>
        </div>
      </div>

      <!-- 阶段五:done - 展示完成态汇总 -->
      <SessionSummary v-else-if="practiceStore.stage === 'done'" />
    </div>
  </AppLayout>
</template>

<style scoped>
.practice-view {
  flex: 1 1 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  padding: 24px;
  gap: 16px;
  max-width: 1100px;
  margin: 0 auto;
  width: 100%;
  overflow-y: auto;
}

/* ===== 顶部导航 ===== */
.practice-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border);
  flex-shrink: 0;
}

.back-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  font-size: 13px;
  color: var(--color-text-secondary);
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
}

.back-btn:hover {
  color: var(--color-primary);
  border-color: var(--color-primary);
  background: var(--color-hover);
}

.header-center {
  display: flex;
  align-items: center;
  gap: 8px;
}

.header-icon {
  color: var(--color-primary);
}

.page-title {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.stage-badge {
  font-size: 12px;
  padding: 4px 10px;
  background: var(--color-user-bubble);
  border: 1px solid var(--color-border);
  border-radius: 999px;
  color: var(--color-text-secondary);
  font-weight: 500;
}

.restart-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  font-size: 13px;
  color: var(--color-primary);
  background: var(--color-bg);
  border: 1px solid var(--color-primary);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
}

.restart-btn:hover {
  background: var(--color-hover);
}

/* ===== 错误条 ===== */
.error-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-radius: 8px;
  background: #fef0f0;
  border: 1px solid #f56c6c;
  color: #f56c6c;
  font-size: 13px;
  flex-shrink: 0;
}

/* ===== 加载态 ===== */
.loading-state {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: var(--color-text-secondary);
}

.spinner {
  color: var(--color-primary);
  animation: spin 1s linear infinite;
}

.loading-text {
  font-size: 14px;
  margin: 0;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

/* ===== 答题阶段 ===== */
.quiz-stage {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.progress-row {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
}

.progress-track {
  flex: 1;
  height: 6px;
  background: var(--color-hover);
  border-radius: 999px;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #409eff, #67c23a);
  border-radius: 999px;
  transition: width 0.3s ease;
}

.progress-text {
  font-size: 13px;
  color: var(--color-text-secondary);
  font-weight: 500;
  flex-shrink: 0;
}

/* ===== 题目导航 ===== */
.question-nav {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
}

.nav-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 6px 12px;
  font-size: 13px;
  color: var(--color-text-secondary);
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
}

.nav-btn:hover:not(:disabled) {
  color: var(--color-primary);
  border-color: var(--color-primary);
}

.nav-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.nav-pills {
  flex: 1;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  justify-content: center;
}

.nav-pill {
  min-width: 28px;
  height: 28px;
  padding: 0 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-secondary);
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: 6px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  transition: all 0.15s;
}

.nav-pill:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
}

.nav-pill.active {
  background: var(--color-primary);
  color: #fff;
  border-color: var(--color-primary);
}

.nav-pill.scored {
  color: #67c23a;
  border-color: #67c23a;
}

.nav-pill.scored.active {
  background: #67c23a;
  color: #fff;
  border-color: #67c23a;
}

/* ===== 底部 ===== */
.quiz-footer {
  display: flex;
  justify-content: center;
  padding-top: 8px;
  flex-shrink: 0;
}

.restart-link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 6px 10px;
  font-size: 12px;
  color: var(--color-text-secondary);
  background: transparent;
  border: none;
  cursor: pointer;
  border-radius: 4px;
  transition: all 0.15s;
}

.restart-link:hover {
  color: var(--color-primary);
  background: var(--color-hover);
}

/* ===== 移动端 ===== */
@media (max-width: 768px) {
  .practice-view {
    padding: 12px;
  }

  .question-nav {
    flex-wrap: wrap;
  }

  .nav-pills {
    order: 3;
    width: 100%;
  }
}
</style>
