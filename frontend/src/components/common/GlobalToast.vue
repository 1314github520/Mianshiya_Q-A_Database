<script setup lang="ts">
import { ref, watch } from 'vue'
import { useChatStore } from '../../stores/chat'
import { useDocumentStore } from '../../stores/document'
import { TOAST_AUTO_CLOSE_MS } from '../../config'

/**
 * 全局 Toast 容器
 * 统一监听 chat store 与 document store 的 error 字段,
 * 任一变化时弹出错误提示,避免各页面分散处理错误反馈
 */

const chatStore = useChatStore()
const documentStore = useDocumentStore()

/** toast 消息列表(支持多条堆叠,实际场景一般只 1-2 条) */
const toasts = ref<{ id: number; message: string }[]>([])
let toastId = 0

function pushToast(message: string) {
  const id = ++toastId
  toasts.value.push({ id, message })
  // 自动消失
  setTimeout(() => {
    dismiss(id)
  }, TOAST_AUTO_CLOSE_MS)
}

function dismiss(id: number) {
  const idx = toasts.value.findIndex((t) => t.id === id)
  if (idx !== -1) toasts.value.splice(idx, 1)
}

// 监听 chat store error
watch(
  () => chatStore.error,
  (msg) => {
    if (msg) {
      pushToast(msg)
      chatStore.clearError()
    }
  },
)

// 监听 document store error
watch(
  () => documentStore.error,
  (msg) => {
    if (msg) {
      pushToast(msg)
      // 通过 action 清除,遵守单向数据流(禁止外部直接赋值 store state)
      documentStore.clearError()
    }
  },
)
</script>

<template>
  <TransitionGroup name="toast" tag="div" class="toast-container" aria-live="polite">
    <div
      v-for="toast in toasts"
      :key="toast.id"
      class="toast-item"
      role="alert"
      @click="dismiss(toast.id)"
    >
      <svg class="toast-icon" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
        <path
          d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 15h2v-2h-2v2zm0-4h2V7h-2v6z"
          fill="currentColor"
        />
      </svg>
      <span class="toast-text">{{ toast.message }}</span>
    </div>
  </TransitionGroup>
</template>

<style scoped>
.toast-container {
  position: fixed;
  top: 20px;
  right: 20px;
  z-index: 9999;
  display: flex;
  flex-direction: column;
  gap: 8px;
  pointer-events: none;
}

.toast-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: #fff;
  border: 1px solid var(--color-danger, #f56c6c);
  border-left: 4px solid var(--color-danger, #f56c6c);
  border-radius: var(--radius-md);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  color: var(--color-text-primary);
  font-size: 13px;
  max-width: 360px;
  cursor: pointer;
  pointer-events: auto;
}

.toast-icon {
  color: var(--color-danger, #f56c6c);
  flex-shrink: 0;
}

.toast-text {
  flex: 1;
  word-break: break-word;
}

/* ===== 进出动画 ===== */
.toast-enter-active,
.toast-leave-active {
  transition: all 0.3s ease;
}

.toast-enter-from {
  opacity: 0;
  transform: translateX(20px);
}

.toast-leave-to {
  opacity: 0;
  transform: translateX(20px);
}
</style>
