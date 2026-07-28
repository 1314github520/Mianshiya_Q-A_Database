<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import type { Message } from '../types'
import { ASSISTANT_AVATAR_TEXT, COPY_FEEDBACK_MS } from '../config'
import { getMarkdownRenderer } from '../utils/markdown'
import { copyText } from '../utils/clipboard'
import { useChatStore } from '../stores/chat'
import SourceList from './chat/SourceList.vue'
import RecommendList from './chat/RecommendList.vue'

const props = defineProps<{ message: Message }>()
defineEmits<{ (e: 'regenerate'): void }>()

const chatStore = useChatStore()

// markdown-it 全局单例,所有 MessageItem 实例共用一份
// 代码块复制按钮已通过 renderer.rules.fence 在渲染层注入,无需字符串后处理
const md = getMarkdownRenderer()

const copied = ref(false)
const codeBtnFeedback = ref<{ btn: HTMLButtonElement; original: string | null; timer: number } | null>(null)

// 收集所有 setTimeout 定时器 ID,组件卸载时统一清理,避免内存泄漏
// (用户切换会话/路由时,MessageItem 被卸载,残留 timer 仍会执行 ref 赋值/DOM 操作)
const pendingTimers: number[] = []

/** 注册定时器并返回 ID(便于统一清理) */
function registerTimer(fn: () => void, delay: number): number {
  const id = window.setTimeout(fn, delay)
  pendingTimers.push(id)
  return id
}

/**
 * 已完成的 markdown HTML(仅非 streaming 时使用)
 * streaming 期间走纯文本分支,避免每次增量都全量重渲染 + 高亮,显著降低长回复卡顿
 */
const renderedHtml = computed(() => {
  if (props.message.streaming) return ''
  return md.render(props.message.content || '')
})

/** 是否展示思考中加载动画:assistant 流式且尚无内容 */
const showThinking = computed(
  () => props.message.role === 'assistant' && props.message.streaming && !props.message.content,
)

/** 已展开的 tool_use 索引集合(支持多展开,便于多工具结果对比查看) */
const expandedToolIdxSet = ref<Set<number>>(new Set())

function toggleToolResults(idx: number): void {
  const set = new Set(expandedToolIdxSet.value)
  if (set.has(idx)) set.delete(idx)
  else set.add(idx)
  expandedToolIdxSet.value = set
}

/**
 * 点击 markdown 内容区域:委托处理代码块复制按钮
 * 按钮由 renderer.rules.fence 注入,带 .copy-code-btn 类
 */
async function handleContentClick(e: MouseEvent) {
  const target = e.target as HTMLElement
  const btn = target.closest('.copy-code-btn') as HTMLButtonElement | null
  if (!btn) return
  const pre = btn.closest('pre')
  const code = pre?.querySelector('code')
  const text = code?.textContent ?? ''
  const ok = await copyText(text)
  if (ok) {
    // 清除上一次反馈定时器,避免快速连点错乱
    if (codeBtnFeedback.value) {
      clearTimeout(codeBtnFeedback.value.timer)
    }
    const original = btn.textContent
    btn.textContent = '已复制'
    const timer = registerTimer(() => {
      if (codeBtnFeedback.value?.btn === btn && original !== null) {
        btn.textContent = original
      }
      codeBtnFeedback.value = null
    }, COPY_FEEDBACK_MS)
    codeBtnFeedback.value = { btn, original, timer }
  }
}

/** 复制整条消息原文 */
async function copyAll() {
  const ok = await copyText(props.message.content)
  if (ok) {
    copied.value = true
    registerTimer(() => {
      copied.value = false
    }, COPY_FEEDBACK_MS)
  }
}

/** 推荐题目:调用 store 根据前一条用户消息检索向量库返回相似题目 */
function handleRecommend() {
  chatStore.recommendQuestions(props.message.id)
}

// 组件卸载前清理所有未触发的定时器,避免对已卸载组件的 ref/DOM 操作
onBeforeUnmount(() => {
  pendingTimers.forEach((id) => clearTimeout(id))
  pendingTimers.length = 0
})
</script>

<template>
  <div class="message-item" :class="message.role">
    <div v-if="message.role === 'assistant'" class="avatar">{{ ASSISTANT_AVATAR_TEXT }}</div>
    <div class="message-body">
      <template v-if="message.role === 'assistant'">
        <!-- 已完成回复:走 markdown 渲染 -->
        <div
          v-if="message.content && !message.streaming"
          class="content markdown-body"
          v-html="renderedHtml"
          @click="handleContentClick"
        ></div>
        <!-- 流式生成中:走纯文本 + 末尾光标,避免每次增量全量重渲染 -->
        <div
          v-else-if="message.content && message.streaming"
          class="content streaming-text"
        >
          <pre class="streaming-pre">{{ message.content }}<span class="streaming-cursor">▍</span></pre>
        </div>
        <!-- 思考中加载动画 -->
        <div v-else-if="showThinking" class="thinking-dots">
          <span class="dot"></span>
          <span class="dot"></span>
          <span class="dot"></span>
          <span class="thinking-text">思考中</span>
        </div>
      </template>
      <template v-else>
        <div class="content user-content">{{ message.content }}</div>
      </template>
      <SourceList
        v-if="message.role === 'assistant' && message.sources && message.sources.length > 0"
        :sources="message.sources"
      />
      <div class="action-bar" v-if="message.content && !message.streaming">
        <button class="action-btn" @click="copyAll">
          {{ copied ? '已复制' : '复制' }}
        </button>
        <button
          v-if="message.role === 'assistant'"
          class="action-btn"
          @click="$emit('regenerate')"
        >
          重新生成
        </button>
        <button
          v-if="message.role === 'assistant'"
          class="action-btn"
          :disabled="message.loading_recommend"
          @click="handleRecommend"
        >
          <span v-if="message.loading_recommend">推荐中...</span>
          <span v-else>推荐题目</span>
        </button>
      </div>
      <!-- 推荐题目列表(已触发推荐时渲染,含空结果提示) -->
      <RecommendList
        v-if="message.role === 'assistant' && message.recommended_questions !== undefined && !message.loading_recommend"
        :questions="message.recommended_questions"
      />
      <!-- 工具使用指示器(显示在 assistant 回复底部) -->
      <div v-if="message.role === 'assistant' && message.tool_usages?.length" class="tool-usage-bar">
        <template v-for="(usage, idx) in message.tool_usages" :key="idx">
          <div
            class="tool-badge"
            :class="{ expanded: expandedToolIdxSet.has(idx), clickable: usage.results?.length }"
            :title="usage.results?.length ? '点击查看搜索结果' : usage.tool_name"
            @click="usage.results?.length && toggleToolResults(idx)"
          >
            <svg v-if="usage.page_count > 0" class="tool-icon" viewBox="0 0 24 24" width="16" height="16">
              <path
                d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z"
                fill="currentColor"
              />
            </svg>
            <span v-if="usage.page_count > 0">{{ usage.page_count }} 个网页</span>
            <span v-else>{{ usage.tool_name }}</span>
            <svg v-if="usage.results?.length" class="chevron-icon" viewBox="0 0 24 24" width="14" height="14">
              <path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </div>
          <!-- 展开的搜索结果列表 -->
          <div v-if="expandedToolIdxSet.has(idx) && usage.results?.length" class="tool-results">
            <a
              v-for="(result, rIdx) in usage.results"
              :key="rIdx"
              :href="result.url"
              target="_blank"
              rel="noopener noreferrer"
              class="result-item"
            >
              <span class="result-title">{{ result.title }}</span>
              <span class="result-url">{{ result.url }}</span>
            </a>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.message-item {
  display: flex;
  gap: 12px;
  margin-bottom: 24px;
  align-items: flex-start;
}

.message-item.user {
  flex-direction: row-reverse;
}

.avatar {
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: var(--color-primary);
  color: #fff;
  font-size: 12px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
}

.message-body {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.message-item.user .message-body {
  max-width: 80%;
  align-items: flex-end;
}

/* 移动端:用户气泡更宽,减少留白 */
@media (max-width: 768px) {
  .message-item {
    gap: 8px;
    margin-bottom: 16px;
  }

  .avatar {
    width: 28px;
    height: 28px;
    font-size: 11px;
  }

  .message-item.user .message-body {
    max-width: 88%;
  }

  .content {
    font-size: 14px;
  }
}

.message-item.assistant .message-body {
  width: 100%;
}

.content {
  font-size: 15px;
  line-height: 1.7;
  color: var(--color-text-primary);
  word-wrap: break-word;
  overflow-wrap: break-word;
}

.user-content {
  background: var(--color-user-bubble);
  padding: 10px 14px;
  border-radius: var(--radius-lg);
  white-space: pre-wrap;
}

/* ===== 流式纯文本展示 ===== */
.streaming-text {
  width: 100%;
}

.streaming-pre {
  margin: 0;
  padding: 0;
  background: transparent;
  font-family: inherit;
  font-size: inherit;
  line-height: inherit;
  color: inherit;
  white-space: pre-wrap;
  word-wrap: break-word;
  overflow-wrap: break-word;
}

.markdown-body {
  width: 100%;
}

/* ===== 思考中加载动画 ===== */
.thinking-dots {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 8px 0;
}

.thinking-dots .dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--color-text-secondary);
  animation: dot-bounce 1.2s infinite ease-in-out;
}

.thinking-dots .dot:nth-child(2) {
  animation-delay: 0.15s;
}

.thinking-dots .dot:nth-child(3) {
  animation-delay: 0.3s;
}

.thinking-text {
  font-size: 13px;
  color: var(--color-text-secondary);
  margin-left: 4px;
}

@keyframes dot-bounce {
  0%,
  60%,
  100% {
    transform: translateY(0);
    opacity: 0.4;
  }
  30% {
    transform: translateY(-5px);
    opacity: 1;
  }
}

/* ===== 操作栏 ===== */
.action-bar {
  display: flex;
  gap: 8px;
  margin-top: 6px;
  opacity: 0;
  transition: opacity 0.2s;
}

.message-item:hover .action-bar {
  opacity: 1;
}

/* 移动端:操作栏常驻显示(hover 在触屏无效) */
@media (max-width: 768px) {
  .action-bar {
    opacity: 1;
  }
}

.action-btn {
  background: transparent;
  border: 1px solid var(--color-border);
  color: var(--color-text-secondary);
  padding: 4px 10px;
  font-size: 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  font-family: inherit;
  transition: color 0.2s, border-color 0.2s, background 0.2s;
}

.action-btn:hover {
  color: var(--color-primary);
  border-color: var(--color-primary);
  background: var(--color-hover);
}

/* ===== markdown 渲染样式 ===== */
.markdown-body :deep(p) {
  margin: 0 0 12px;
}

.markdown-body :deep(p:last-child) {
  margin-bottom: 0;
}

.markdown-body :deep(h1),
.markdown-body :deep(h2),
.markdown-body :deep(h3),
.markdown-body :deep(h4),
.markdown-body :deep(h5),
.markdown-body :deep(h6) {
  margin: 18px 0 10px;
  font-weight: 600;
  line-height: 1.4;
}

.markdown-body :deep(h1) {
  font-size: 1.5em;
}

.markdown-body :deep(h2) {
  font-size: 1.3em;
}

.markdown-body :deep(h3) {
  font-size: 1.15em;
}

.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  margin: 0 0 12px;
  padding-left: 24px;
}

.markdown-body :deep(li) {
  margin: 4px 0;
}

.markdown-body :deep(a) {
  color: var(--color-primary);
  text-decoration: none;
}

.markdown-body :deep(a:hover) {
  text-decoration: underline;
}

.markdown-body :deep(blockquote) {
  margin: 0 0 12px;
  padding: 8px 14px;
  border-left: 3px solid var(--color-primary);
  background: var(--color-hover);
  color: var(--color-text-secondary);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
}

.markdown-body :deep(code) {
  background: var(--color-hover);
  padding: 2px 6px;
  border-radius: var(--radius-sm);
  font-family: "SFMono-Regular", Consolas, "Liberation Mono", Menlo, monospace;
  font-size: 0.9em;
}

.markdown-body :deep(pre) {
  position: relative;
  margin: 0 0 12px;
  padding: 14px 16px;
  border-radius: var(--radius-md);
  overflow: auto;
  background: #f6f8fa;
}

.markdown-body :deep(pre code) {
  background: transparent;
  padding: 0;
  font-size: 13px;
  line-height: 1.6;
}

.markdown-body :deep(table) {
  border-collapse: collapse;
  margin: 0 0 12px;
  width: 100%;
  display: block;
  overflow-x: auto;
}

.markdown-body :deep(th),
.markdown-body :deep(td) {
  border: 1px solid var(--color-border);
  padding: 8px 12px;
  text-align: left;
}

.markdown-body :deep(th) {
  background: var(--color-hover);
  font-weight: 600;
}

.markdown-body :deep(hr) {
  border: none;
  border-top: 1px solid var(--color-border);
  margin: 16px 0;
}

/* ===== 代码块复制按钮(由 renderer.rules.fence 注入) ===== */
.markdown-body :deep(.copy-code-btn) {
  position: absolute;
  top: 8px;
  right: 8px;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  color: var(--color-text-secondary);
  font-size: 12px;
  padding: 3px 8px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  opacity: 0;
  font-family: inherit;
  transition: opacity 0.2s, color 0.2s, border-color 0.2s;
}

.markdown-body :deep(pre:hover .copy-code-btn) {
  opacity: 1;
}

.markdown-body :deep(.copy-code-btn:hover) {
  color: var(--color-primary);
  border-color: var(--color-primary);
}

/* ===== 流式光标(纯文本末尾,位置正确) ===== */
.streaming-cursor {
  display: inline-block;
  color: var(--color-primary);
  font-weight: bold;
  animation: cursor-blink 1s steps(2) infinite;
}

@keyframes cursor-blink {
  0%,
  50% {
    opacity: 1;
  }
  50.01%,
  100% {
    opacity: 0;
  }
}

/* ===== 工具使用指示器 ===== */
.tool-usage-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}

.tool-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  font-size: 12px;
  color: var(--color-text-secondary);
  background: var(--color-sidebar-bg);
  cursor: default;
  transition: border-color 0.2s, color 0.2s, background 0.2s;
}

.tool-badge.clickable {
  cursor: pointer;
}

.tool-badge.clickable:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
}

.tool-badge.expanded {
  border-color: var(--color-primary);
  color: var(--color-primary);
  background: var(--color-user-bubble);
}

.chevron-icon {
  flex-shrink: 0;
  transition: transform 0.2s ease;
}

.tool-badge.expanded .chevron-icon {
  transform: rotate(180deg);
}

.tool-icon {
  flex-shrink: 0;
}

/* 搜索结果展开列表 */
.tool-results {
  flex-basis: 100%;
  margin-top: 6px;
  padding: 8px 12px;
  border-left: 3px solid var(--color-primary);
  background: var(--color-sidebar-bg);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.result-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  text-decoration: none;
  padding: 4px 6px;
  border-radius: var(--radius-sm);
  transition: background 0.15s ease;
}

.result-item:hover {
  background: var(--color-hover);
}

.result-title {
  font-size: 13px;
  color: var(--color-primary);
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.result-url {
  font-size: 11px;
  color: var(--color-text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
