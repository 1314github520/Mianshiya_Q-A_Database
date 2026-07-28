<script setup lang="ts">
import { nextTick, ref } from 'vue'

/**
 * 通用确认对话框
 * 替代 window.confirm,提供统一风格、可访问的确认交互
 *
 * 使用方式:
 *   <ConfirmDialog ref="confirmRef" />
 *   const ok = await confirmRef.value?.ask({ title: '确认删除?', message: '...', danger: true })
 *   if (ok) { ... }
 */
interface ConfirmOptions {
  title?: string
  message?: string
  confirmText?: string
  cancelText?: string
  danger?: boolean
}

const visible = ref(false)
const options = ref<Required<ConfirmOptions>>({
  title: '确认操作',
  message: '',
  confirmText: '确定',
  cancelText: '取消',
  danger: false,
})
let resolver: ((ok: boolean) => void) | null = null
const inputRef = ref<HTMLButtonElement | null>(null)

/** 打开确认对话框,返回 Promise<boolean>,点击确定返回 true
 *
 * 重入保护:若上一次 ask 的 Promise 尚未 resolve(用户未点确定/取消),
 * 先以 false 解决上一个 Promise,避免其永久 pending 导致调用方
 * `await confirmRef.value?.ask(...)` 卡死。
 */
function ask(opts: ConfirmOptions): Promise<boolean> {
  // 解决上一个未完成的 Promise(若有),避免内存泄漏与逻辑卡死
  if (resolver) {
    close(false)
  }
  options.value = {
    title: opts.title ?? '确认操作',
    message: opts.message ?? '',
    confirmText: opts.confirmText ?? '确定',
    cancelText: opts.cancelText ?? '取消',
    danger: opts.danger ?? false,
  }
  visible.value = true
  // 打开后自动聚焦确认按钮(便于键盘操作)
  nextTick(() => {
    inputRef.value?.focus()
  })
  return new Promise<boolean>((resolve) => {
    resolver = resolve
  })
}

function close(ok: boolean) {
  visible.value = false
  resolver?.(ok)
  resolver = null
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.preventDefault()
    close(false)
  } else if (e.key === 'Enter') {
    e.preventDefault()
    close(true)
  }
}

defineExpose({ ask })
</script>

<template>
  <Transition name="modal">
    <div
      v-if="visible"
      class="confirm-overlay"
      @click.self="close(false)"
      @keydown="onKeydown"
    >
      <div
        class="confirm-modal"
        role="dialog"
        aria-modal="true"
        :aria-label="options.title"
      >
        <h3 class="confirm-title">{{ options.title }}</h3>
        <p v-if="options.message" class="confirm-message">{{ options.message }}</p>
        <div class="confirm-actions">
          <button
            class="btn-cancel"
            type="button"
            @click="close(false)"
          >
            {{ options.cancelText }}
          </button>
          <button
            ref="inputRef"
            class="btn-confirm"
            type="button"
            :class="{ danger: options.danger }"
            @click="close(true)"
          >
            {{ options.confirmText }}
          </button>
        </div>
      </div>
    </div>
  </Transition>
</template>

<style scoped>
.confirm-overlay {
  position: fixed;
  inset: 0;
  z-index: 3000;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  align-items: center;
  justify-content: center;
}

.confirm-modal {
  background: #fff;
  border-radius: var(--radius-md);
  padding: 20px 24px;
  min-width: 320px;
  max-width: 420px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2);
}

.confirm-title {
  margin: 0 0 8px;
  font-size: 16px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.confirm-message {
  margin: 0 0 16px;
  font-size: 14px;
  line-height: 1.6;
  color: var(--color-text-secondary);
  word-break: break-word;
}

.confirm-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.btn-cancel,
.btn-confirm {
  padding: 7px 18px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: 13px;
  font-family: inherit;
  cursor: pointer;
  transition: background 0.12s ease, border-color 0.12s ease;
}

.btn-cancel {
  background: #fff;
  color: var(--color-text-primary);
}

.btn-cancel:hover {
  background: var(--color-hover);
}

.btn-confirm {
  background: var(--color-primary);
  color: #fff;
  border-color: var(--color-primary);
}

.btn-confirm:hover {
  background: var(--color-primary-hover, var(--color-primary));
}

.btn-confirm.danger {
  background: var(--color-danger, #f56c6c);
  border-color: var(--color-danger, #f56c6c);
}

.btn-confirm.danger:hover {
  background: var(--color-danger-hover, #e05555);
}

/* ===== 进出动画 ===== */
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.2s ease;
}

.modal-enter-active .confirm-modal,
.modal-leave-active .confirm-modal {
  transition: transform 0.2s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-from .confirm-modal,
.modal-leave-to .confirm-modal {
  transform: scale(0.95);
}
</style>
