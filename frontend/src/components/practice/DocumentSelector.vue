<script setup lang="ts">
/**
 * 文档选择器(练习评估开始前的入口)
 * 展示所有 ready 状态文档,允许用户选择 + 设置抽题数 + 点击开始
 * 选择文档后展示该文档的历史练习列表(可点击恢复 / 可删除)
 */
import { computed, ref, watch } from 'vue'
import { CheckCircle2, Clock, FileText, GraduationCap, History, Play, Trash2 } from 'lucide-vue-next'
import { useDocumentStore } from '../../stores/document'
import { usePracticeStore } from '../../stores/practice'
import ConfirmDialog from '../common/ConfirmDialog.vue'

const documentStore = useDocumentStore()
const practiceStore = usePracticeStore()

/** 选中的文档 id */
const selectedDocId = ref<string | null>(null)
/** 抽题数量(1-10) */
const questionCount = ref(10)

/** ConfirmDialog 引用(用于删除历史记录的二次确认) */
const confirmRef = ref<InstanceType<typeof ConfirmDialog> | null>(null)

/** 过滤出 ready 状态文档 */
const readyDocs = computed(() =>
  documentStore.documents.filter((d) => d.status === 'ready'),
)

/** 是否有可用文档(已选 + ready) */
const canStart = computed(
  () => !!selectedDocId.value && readyDocs.value.length > 0,
)

/** 选中文档变化时,加载该文档的历史练习列表 */
watch(selectedDocId, (id) => {
  if (id) {
    void practiceStore.loadSessions(id)
  } else {
    practiceStore.sessions.length = 0
  }
})

/** 触发开始练习 */
async function handleStart(): Promise<void> {
  if (!selectedDocId.value) return
  const doc = readyDocs.value.find((d) => d.id === selectedDocId.value)
  if (!doc) return
  try {
    await practiceStore.startPractice(
      selectedDocId.value,
      questionCount.value,
    )
  } catch {
    // 错误已由 store 写入 error
  }
}

/** 恢复某次历史练习(拉取详情后由 store 切到 answering/done 阶段) */
async function handleResume(sessionId: string): Promise<void> {
  try {
    await practiceStore.resumeSession(sessionId)
  } catch {
    // 错误已由 store 写入 error
  }
}

/**
 * 删除某条历史练习(用户主动操作,已完成也可删)
 * 用 ConfirmDialog 二次确认,避免误删
 */
async function handleDeleteHistory(
  sessionId: string,
  event: Event,
): Promise<void> {
  // 阻止冒泡,避免触发外层 history-item 的 handleResume
  event.stopPropagation()
  const ok = await confirmRef.value?.ask({
    title: '删除历史练习',
    message: '删除后该次练习的题目、答案与评分将无法恢复,确定继续吗?',
    confirmText: '删除',
    cancelText: '取消',
    danger: true,
  })
  if (!ok) return
  try {
    await practiceStore.deleteSession(sessionId)
  } catch (e) {
    practiceStore.error = e instanceof Error ? e.message : '删除历史练习失败'
  }
}

/** 评分对应的颜色(与 QuestionCard 中保持一致) */
function getScoreColor(score: number | null): string {
  if (score === null) return 'var(--color-text-secondary)'
  if (score >= 90) return '#67c23a'
  if (score >= 75) return '#409eff'
  if (score >= 60) return '#e6a23c'
  return '#f56c6c'
}

/** 格式化会话时间(取 HH:MM,空则占位 -) */
function formatTime(iso: string | null): string {
  if (!iso) return '—'
  return iso.slice(11, 16) || '—'
}
</script>

<template>
  <div class="document-selector">
    <div class="selector-card">
      <!-- 标题区 -->
      <div class="card-header">
        <div class="header-icon-wrap">
          <GraduationCap :size="24" />
        </div>
        <div class="header-text">
          <h2 class="card-title">开始一次练习</h2>
          <p class="card-subtitle">从已上传的文档中随机抽取题目,作答后由 AI 智能评分</p>
        </div>
      </div>

      <!-- 抽题数量设置 -->
      <div class="setting-row">
        <label class="setting-label">抽题数量</label>
        <div class="counter">
          <button
            class="counter-btn"
            type="button"
            :disabled="questionCount <= 1"
            @click="questionCount = Math.max(1, questionCount - 1)"
          >−</button>
          <span class="counter-value">{{ questionCount }}</span>
          <button
            class="counter-btn"
            type="button"
            :disabled="questionCount >= 10"
            @click="questionCount = Math.min(10, questionCount + 1)"
          >+</button>
        </div>
        <span class="counter-hint">(1-10 道题)</span>
      </div>

      <!-- 文档列表 -->
      <div class="doc-section">
        <label class="setting-label">选择文档</label>
        <div v-if="readyDocs.length === 0" class="empty-docs">
          <FileText :size="32" />
          <p>暂无可用文档</p>
          <p class="empty-hint">请先上传并等待文档处理完成</p>
        </div>
        <div v-else class="doc-list">
          <button
            v-for="doc in readyDocs"
            :key="doc.id"
            class="doc-item"
            :class="{ selected: selectedDocId === doc.id }"
            type="button"
            @click="selectedDocId = doc.id"
          >
            <FileText class="doc-icon" :size="18" />
            <div class="doc-info">
              <div class="doc-name">{{ doc.original_name }}</div>
              <div class="doc-meta">
                {{ doc.chunk_count }} 道题
              </div>
            </div>
            <CheckCircle2
              v-if="selectedDocId === doc.id"
              class="check-icon"
              :size="20"
            />
          </button>
        </div>
      </div>

      <!-- 开始按钮 -->
      <button
        class="start-btn"
        type="button"
        :disabled="!canStart"
        @click="handleStart"
      >
        <Play :size="16" />
        <span>开始练习</span>
      </button>

      <!-- 历史练习(选中文档后才加载,点击可恢复会话) -->
      <div v-if="selectedDocId" class="history-section">
        <div class="history-header">
          <History :size="14" />
          <span>历史练习</span>
          <span v-if="practiceStore.sessionsLoading" class="history-loading">加载中...</span>
          <span v-else-if="practiceStore.sessions.length > 0" class="history-count">
            共 {{ practiceStore.sessions.length }} 次
          </span>
        </div>
        <div v-if="practiceStore.sessions.length === 0 && !practiceStore.sessionsLoading" class="history-empty">
          暂无历史练习,点击上方"开始练习"创建第一次
        </div>
        <ul v-else class="history-list">
          <li
            v-for="s in practiceStore.sessions"
            :key="s.session_id"
            class="history-item"
            tabindex="0"
            :title="`${s.total_questions} 道题 · 已完成 ${s.completed_count}`"
            @click="handleResume(s.session_id)"
            @keyup.enter="handleResume(s.session_id)"
          >
            <div class="history-main">
              <div class="history-row1">
                <Clock :size="12" />
                <span class="history-time">{{ formatTime(s.created_at) }}</span>
                <span class="history-progress">
                  {{ s.completed_count }} / {{ s.total_questions }}
                </span>
              </div>
              <div class="history-row2">
                <span
                  v-if="s.average_score !== null"
                  class="history-score"
                  :style="{ color: getScoreColor(s.average_score) }"
                >
                  {{ s.average_score }} 分
                </span>
                <span v-else class="history-score pending">未完成</span>
                <span v-if="s.completed_at" class="history-done">已完成</span>
                <span v-else class="history-done pending">进行中</span>
              </div>
            </div>
            <!-- 手动删除按钮(@click.stop 避免触发外层 handleResume) -->
            <button
              class="history-delete-btn"
              type="button"
              title="删除该条历史练习"
              aria-label="删除该条历史练习"
              @click="handleDeleteHistory(s.session_id, $event)"
            >
              <Trash2 :size="14" />
            </button>
          </li>
        </ul>
      </div>
    </div>

    <!-- 通用确认对话框(删除历史练习用) -->
    <ConfirmDialog ref="confirmRef" />
  </div>
</template>

<style scoped>
.document-selector {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.selector-card {
  width: 100%;
  max-width: 720px;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: 12px;
  padding: 32px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.06);
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.card-header {
  display: flex;
  align-items: center;
  gap: 16px;
}

.header-icon-wrap {
  width: 48px;
  height: 48px;
  border-radius: 12px;
  background: linear-gradient(135deg, #409eff 0%, #3a8ee6 100%);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 4px 12px rgba(64, 158, 255, 0.3);
}

.card-title {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.card-subtitle {
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--color-text-secondary);
}

.setting-row {
  display: flex;
  align-items: center;
  gap: 12px;
}

.setting-label {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-primary);
  min-width: 80px;
}

.counter {
  display: inline-flex;
  align-items: center;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  overflow: hidden;
}

.counter-btn {
  width: 32px;
  height: 32px;
  background: var(--color-bg);
  border: none;
  color: var(--color-text-secondary);
  font-size: 18px;
  cursor: pointer;
  transition: all 0.15s;
}

.counter-btn:hover:not(:disabled) {
  background: var(--color-hover);
  color: var(--color-primary);
}

.counter-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.counter-value {
  min-width: 40px;
  text-align: center;
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-primary);
  border-left: 1px solid var(--color-border);
  border-right: 1px solid var(--color-border);
  line-height: 32px;
}

.counter-hint {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.doc-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.doc-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 360px;
  overflow-y: auto;
  padding: 4px;
}

.doc-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  background: var(--color-bg);
  border: 1.5px solid var(--color-border);
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.15s;
  text-align: left;
  font-family: inherit;
}

.doc-item:hover {
  border-color: var(--color-primary);
  background: var(--color-hover);
}

.doc-item.selected {
  border-color: var(--color-primary);
  background: var(--color-user-bubble);
  box-shadow: 0 0 0 2px rgba(64, 158, 255, 0.15);
}

.doc-icon {
  color: var(--color-text-secondary);
  flex-shrink: 0;
}

.doc-item.selected .doc-icon {
  color: var(--color-primary);
}

.doc-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.doc-name {
  font-size: 14px;
  font-weight: 500;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.doc-meta {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.check-icon {
  color: var(--color-primary);
  flex-shrink: 0;
}

.empty-docs {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 48px 20px;
  color: var(--color-text-secondary);
  text-align: center;
  border: 1px dashed var(--color-border);
  border-radius: 8px;
}

.empty-docs p {
  margin: 0;
  font-size: 14px;
}

.empty-hint {
  font-size: 12px;
  opacity: 0.7;
}

.start-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 12px 24px;
  font-size: 15px;
  font-weight: 600;
  color: #fff;
  background: linear-gradient(135deg, #409eff 0%, #3a8ee6 100%);
  border: none;
  border-radius: 8px;
  cursor: pointer;
  box-shadow: 0 4px 12px rgba(64, 158, 255, 0.3);
  transition: all 0.2s;
}

.start-btn:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 6px 16px rgba(64, 158, 255, 0.4);
}

.start-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  box-shadow: none;
}

/* ===== 历史练习列表 ===== */
.history-section {
  display: flex;
  flex-direction: column;
  gap: 10px;
  border-top: 1px solid var(--color-border);
  padding-top: 20px;
}

.history-header {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-secondary);
}

.history-loading,
.history-count {
  margin-left: auto;
  font-size: 11px;
  font-weight: 400;
  color: var(--color-text-secondary);
  opacity: 0.7;
}

.history-empty {
  padding: 20px 16px;
  text-align: center;
  font-size: 12px;
  color: var(--color-text-secondary);
  background: var(--color-sidebar-bg);
  border: 1px dashed var(--color-border);
  border-radius: 8px;
}

.history-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 240px;
  overflow-y: auto;
}

.history-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.15s;
  outline: none;
}

.history-item:hover,
.history-item:focus-visible {
  border-color: var(--color-primary);
  background: var(--color-hover);
  transform: translateX(2px);
}

.history-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.history-row1 {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.history-time {
  font-family: Consolas, Monaco, 'Courier New', monospace;
  font-weight: 500;
}

.history-progress {
  margin-left: auto;
  font-weight: 500;
  color: var(--color-text-primary);
}

.history-row2 {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}

.history-score {
  font-weight: 700;
  font-family: Consolas, Monaco, 'Courier New', monospace;
  font-size: 14px;
}

.history-score.pending {
  color: var(--color-text-secondary);
  font-weight: 500;
  font-size: 12px;
}

.history-done {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 4px;
  background: #67c23a;
  color: #fff;
}

.history-done.pending {
  background: #e6a23c;
}

/* 手动删除按钮:默认半透明,hover/聚焦时变红 */
.history-delete-btn {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  padding: 0;
  color: var(--color-text-secondary);
  background: transparent;
  border: 1px solid transparent;
  border-radius: 6px;
  cursor: pointer;
  opacity: 0.5;
  transition: all 0.15s;
}

.history-item:hover .history-delete-btn,
.history-item:focus-within .history-delete-btn,
.history-delete-btn:hover,
.history-delete-btn:focus-visible {
  opacity: 1;
  color: var(--color-danger, #f56c6c);
  background: var(--color-danger-bg, rgba(245, 108, 108, 0.1));
  border-color: var(--color-danger, #f56c6c);
}

.history-delete-btn:focus-visible {
  outline: 2px solid var(--color-danger, #f56c6c);
  outline-offset: 1px;
}
</style>
