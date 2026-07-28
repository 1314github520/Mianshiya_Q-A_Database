<script setup lang="ts">
import { inject } from 'vue'
import { useChatStore } from '../stores/chat'

const store = useChatStore()

const toggleSidebar = inject<() => void>('toggleSidebar', () => {})

function onModelChange(e: Event) {
  const target = e.target as HTMLSelectElement
  store.setModel(target.value)
}

function onThinkingChange(e: Event) {
  const target = e.target as HTMLInputElement
  store.toggleThinking(target.checked)
}
</script>

<template>
  <header class="chat-header">
    <div class="header-left">
      <button
        class="toggle-btn"
        type="button"
        title="收起/展开侧边栏"
        aria-label="收起或展开侧边栏"
        @click="toggleSidebar"
      >
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
          <path
            d="M4 6h16v2H4V6zm0 5h16v2H4v-2zm0 5h16v2H4v-2z"
            fill="currentColor"
          />
        </svg>
      </button>
      <div class="select-wrap">
        <select
          class="model-select"
          :value="store.currentModel"
          aria-label="选择模型"
          @change="onModelChange"
        >
          <option v-for="m in store.models" :key="m.id" :value="m.id">
            {{ m.name }}
          </option>
        </select>
        <svg
          class="select-arrow"
          viewBox="0 0 24 24"
          width="16"
          height="16"
          aria-hidden="true"
        >
          <path
            d="M6 9l6 6 6-6"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
      </div>
    </div>
    <div class="header-right">
      <span class="thinking-label" id="thinking-label">深度思考</span>
      <label
        class="toggle"
        :class="{ on: store.thinking }"
        :title="store.thinking ? '已开启深度思考' : '已关闭深度思考'"
      >
        <input
          type="checkbox"
          :checked="store.thinking"
          role="switch"
          aria-labelledby="thinking-label"
          :aria-checked="store.thinking"
          @change="onThinkingChange"
        />
        <span class="toggle-track"><span class="toggle-thumb" /></span>
      </label>
    </div>
  </header>
</template>

<style scoped>
.chat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 20px;
  border-bottom: 1px solid var(--color-border);
  background: var(--color-bg);
  flex-shrink: 0;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.toggle-btn {
  width: 34px;
  height: 34px;
  border: 1px solid var(--color-border);
  background: var(--color-bg);
  color: var(--color-text-secondary);
  border-radius: var(--radius-sm);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}

.toggle-btn:hover {
  background: var(--color-hover);
  color: var(--color-text-primary);
}

.select-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
}

.model-select {
  appearance: none;
  -webkit-appearance: none;
  padding: 8px 36px 8px 14px;
  font-size: 14px;
  color: var(--color-text-primary);
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  outline: none;
  cursor: pointer;
  transition: border-color 0.2s;
  font-family: inherit;
}

.model-select:hover {
  border-color: var(--color-primary);
}

.model-select:focus {
  border-color: var(--color-primary);
}

.select-arrow {
  position: absolute;
  right: 10px;
  pointer-events: none;
  color: var(--color-text-secondary);
}

.header-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

.thinking-label {
  font-size: 14px;
  color: var(--color-text-secondary);
  user-select: none;
}

.toggle {
  position: relative;
  display: inline-block;
  cursor: pointer;
}

.toggle input {
  position: absolute;
  opacity: 0;
  width: 0;
  height: 0;
}

.toggle-track {
  display: inline-block;
  width: 40px;
  height: 22px;
  background: var(--color-border);
  border-radius: 999px;
  position: relative;
  transition: background 0.25s;
}

.toggle-thumb {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 18px;
  height: 18px;
  background: #fff;
  border-radius: 50%;
  box-shadow: var(--shadow-sm);
  transition: transform 0.25s;
}

.toggle.on .toggle-track {
  background: var(--color-primary);
}

.toggle.on .toggle-thumb {
  transform: translateX(18px);
}

/* ===== 移动端紧凑布局 ===== */
@media (max-width: 768px) {
  .chat-header {
    padding: 8px 12px;
  }

  .header-left {
    gap: 8px;
  }

  .toggle-btn {
    width: 30px;
    height: 30px;
  }

  .model-select {
    padding: 6px 30px 6px 10px;
    font-size: 13px;
  }

  .select-arrow {
    right: 8px;
    width: 14px;
    height: 14px;
  }

  .thinking-label {
    font-size: 12px;
  }

  .toggle-track {
    width: 36px;
    height: 20px;
  }

  .toggle-thumb {
    width: 16px;
    height: 16px;
  }

  .toggle.on .toggle-thumb {
    transform: translateX(16px);
  }
}
</style>
