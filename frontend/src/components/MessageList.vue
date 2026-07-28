<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { useChatStore } from '../stores/chat'
import MessageItem from './MessageItem.vue'
import { ASSISTANT_AVATAR_TEXT, WELCOME_TITLE, WELCOME_SUBTITLE } from '../config'

const store = useChatStore()
const emit = defineEmits<{ (e: 'regenerate'): void }>()

const listRef = ref<HTMLElement | null>(null)
/** 用户是否接近底部(距离 < 阈值),决定流式更新时是否自动滚动 */
const isNearBottom = ref(true)
/** 是否显示"回到底部"悬浮按钮 */
const showScrollBtn = ref(false)

/** 滚动阈值:距底部小于此值视为"接近底部" */
const SCROLL_THRESHOLD = 80

function scrollToBottom() {
  const el = listRef.value
  if (el) el.scrollTop = el.scrollHeight
}

/** 仅在用户接近底部时自动滚动,避免强制打断浏览历史 */
function maybeScrollToBottom() {
  if (isNearBottom.value) {
    nextTick(scrollToBottom)
  }
}

/** 滚动事件:更新 isNearBottom 与 showScrollBtn */
function onScroll() {
  const el = listRef.value
  if (!el) return
  const distance = el.scrollHeight - el.scrollTop - el.clientHeight
  isNearBottom.value = distance < SCROLL_THRESHOLD
  showScrollBtn.value = distance > SCROLL_THRESHOLD * 2
}

// 新增消息时滚动到底部(用户主动发送,必滚)
watch(
  () => store.messages.length,
  () => {
    nextTick(scrollToBottom)
  },
)

// 流式生成过程中内容增长时智能滚动(用户滚离底部时不强制拉回)
watch(
  () => store.messages[store.messages.length - 1]?.content,
  () => {
    maybeScrollToBottom()
  },
)
</script>

<template>
  <div class="message-list" ref="listRef" @scroll="onScroll">
    <div v-if="store.messages.length === 0" class="empty-state">
      <div class="empty-icon">{{ ASSISTANT_AVATAR_TEXT }}</div>
      <h2 class="empty-title">{{ WELCOME_TITLE }}</h2>
      <p class="empty-sub">{{ WELCOME_SUBTITLE }}</p>
    </div>
    <div v-else class="message-list-inner">
      <MessageItem
        v-for="m in store.messages"
        :key="m.id"
        :message="m"
        @regenerate="emit('regenerate')"
      />
    </div>
    <!-- 回到底部悬浮按钮 -->
    <Transition name="scroll-btn">
      <button
        v-if="showScrollBtn"
        class="scroll-bottom-btn"
        type="button"
        aria-label="回到底部"
        title="回到底部"
        @click="scrollToBottom"
      >
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
          <path
            d="M12 16l-6-6 1.41-1.41L12 13.17l4.59-4.58L18 10z"
            fill="currentColor"
          />
        </svg>
      </button>
    </Transition>
  </div>
</template>

<style scoped>
.message-list {
  flex: 1;
  overflow-y: auto;
  padding: 24px 20px;
  position: relative;
}

.message-list-inner {
  max-width: 800px;
  margin: 0 auto;
}

/* ===== 移动端适配 ===== */
@media (max-width: 768px) {
  .message-list {
    padding: 16px 12px;
  }
}

.empty-state {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: var(--color-text-secondary);
}

.empty-icon {
  width: 56px;
  height: 56px;
  border-radius: 50%;
  background: var(--color-primary);
  color: #fff;
  font-size: 18px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: var(--shadow-sm);
}

.empty-title {
  font-size: 22px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.empty-sub {
  font-size: 15px;
}

/* ===== 回到底部按钮 ===== */
.scroll-bottom-btn {
  position: fixed;
  bottom: 120px;
  left: 50%;
  transform: translateX(-50%);
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: 1px solid var(--color-border);
  background: var(--color-bg);
  color: var(--color-text-secondary);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.12);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 10;
  transition: color 0.2s, border-color 0.2s, background 0.2s;
}

.scroll-bottom-btn:hover {
  color: var(--color-primary);
  border-color: var(--color-primary);
}

/* 进出动画 */
.scroll-btn-enter-active,
.scroll-btn-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}

.scroll-btn-enter-from,
.scroll-btn-leave-to {
  opacity: 0;
  transform: translateX(-50%) translateY(10px);
}
</style>
