<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { useChatStore } from '../stores/chat'
import { MAX_INPUT_LENGTH } from '../config'

const store = useChatStore()
const emit = defineEmits<{
  (e: 'send', content: string): void
  (e: 'stop'): void
}>()

const text = ref('')
const textareaRef = ref<HTMLTextAreaElement | null>(null)
/** 文本区最大高度(px),超过后出现滚动条 */
const MAX_HEIGHT = 160

/** 当前已输入字符数 / 上限,用于展示计数 */
const inputCount = computed(() => text.value.length)
/** 是否达到上限(用于视觉提示) */
const isOverLimit = computed(() => inputCount.value >= MAX_INPUT_LENGTH)

/** 自适应高度:重置后按内容高度增长,但不超过 MAX_HEIGHT */
function autoResize() {
  const el = textareaRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = Math.min(el.scrollHeight, MAX_HEIGHT) + 'px'
}

function onInput() {
  // 长度保护:超过上限时截断,防止超长请求导致后端 413/超时
  if (text.value.length > MAX_INPUT_LENGTH) {
    text.value = text.value.slice(0, MAX_INPUT_LENGTH)
  }
  autoResize()
}

function onKeydown(e: KeyboardEvent) {
  // Enter 发送,Shift+Enter 换行;输入法组合期间不触发
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    send()
  }
}

function send() {
  const t = text.value.trim()
  // 空内容或正在发送或达到上限时不允许发送
  if (!t || store.isSending) return
  emit('send', t)
  text.value = ''
  nextTick(autoResize)
}

function stop() {
  emit('stop')
}
</script>

<template>
  <div class="chat-input-wrap">
    <div class="chat-input" :class="{ 'over-limit': isOverLimit }">
      <textarea
        ref="textareaRef"
        v-model="text"
        class="input-area"
        :placeholder="isOverLimit ? `已达到字数上限 ${MAX_INPUT_LENGTH}` : '输入消息...'"
        :maxlength="MAX_INPUT_LENGTH"
        :aria-label="`聊天输入框,最多 ${MAX_INPUT_LENGTH} 个字符`"
        rows="1"
        @input="onInput"
        @keydown="onKeydown"
      ></textarea>
      <div class="actions">
        <button
          v-if="!store.isSending"
          class="send-btn"
          type="button"
          :disabled="!text.trim()"
          :aria-label="text.trim() ? '发送消息' : '请输入内容后再发送'"
          @click="send"
        >
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path d="M3 11l18-8-8 18-2-7-8-3z" fill="currentColor" />
          </svg>
        </button>
        <button
          v-else
          class="stop-btn"
          type="button"
          aria-label="停止生成"
          title="停止生成"
          @click="stop"
        >
          <span class="stop-icon" aria-hidden="true"></span>
        </button>
      </div>
    </div>
    <div class="hint-row">
      <p class="hint">Enter 发送,Shift+Enter 换行</p>
      <p class="counter" :class="{ 'over-limit': isOverLimit }">
        {{ inputCount }} / {{ MAX_INPUT_LENGTH }}
      </p>
    </div>
  </div>
</template>

<style scoped>
.chat-input-wrap {
  flex-shrink: 0;
  border-top: 1px solid var(--color-border);
  background: var(--color-bg);
  box-shadow: var(--shadow-sm);
  padding: 12px 20px 10px;
}

.chat-input {
  max-width: 800px;
  margin: 0 auto;
  display: flex;
  align-items: flex-end;
  gap: 10px;
  background: var(--color-sidebar-bg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: 8px 8px 8px 14px;
  transition: border-color 0.2s;
}

.chat-input:focus-within {
  border-color: var(--color-primary);
}

/* 达到字数上限时输入框边框高亮提示 */
.chat-input.over-limit {
  border-color: var(--color-warning, #e6a23c);
}

.input-area {
  flex: 1;
  border: none;
  outline: none;
  resize: none;
  background: transparent;
  font-size: 15px;
  line-height: 1.5;
  color: var(--color-text-primary);
  font-family: inherit;
  max-height: 160px;
  overflow-y: auto;
  padding: 6px 0;
}

.input-area::placeholder {
  color: var(--color-text-secondary);
}

.actions {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.send-btn {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: none;
  background: var(--color-primary);
  color: #fff;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.2s, transform 0.1s;
}

.send-btn:hover:not(:disabled) {
  background: var(--color-primary-hover);
}

.send-btn:active:not(:disabled) {
  transform: scale(0.95);
}

.send-btn:disabled {
  background: var(--color-border);
  cursor: not-allowed;
}

.stop-btn {
  width: 36px;
  height: 36px;
  border-radius: var(--radius-md);
  border: 1px solid var(--color-border);
  background: var(--color-bg);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.2s;
}

.stop-btn:hover {
  background: var(--color-hover);
}

.stop-icon {
  width: 12px;
  height: 12px;
  background: var(--color-text-primary);
  border-radius: 2px;
}

.hint-row {
  max-width: 800px;
  margin: 6px auto 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.hint {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.counter {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-secondary);
  font-variant-numeric: tabular-nums;
  transition: color 0.15s ease;
}

.counter.over-limit {
  color: var(--color-warning, #e6a23c);
  font-weight: 500;
}

/* ===== 移动端适配 ===== */
@media (max-width: 768px) {
  .chat-input-wrap {
    padding: 8px 10px 6px;
  }

  .chat-input {
    padding: 6px 6px 6px 10px;
  }

  .input-area {
    font-size: 16px; /* iOS 防止自动缩放 */
  }

  .send-btn,
  .stop-btn {
    width: 32px;
    height: 32px;
  }

  .hint-row {
    margin: 4px auto 0;
  }

  .hint {
    font-size: 11px;
  }

  .counter {
    font-size: 11px;
  }
}
</style>
