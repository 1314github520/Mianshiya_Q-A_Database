<script setup lang="ts">
import { computed, inject, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { FileText, GraduationCap } from 'lucide-vue-next'
import { useRouter } from 'vue-router'
import { useChatStore } from '../stores/chat'
import type { Conversation } from '../types'
import ConfirmDialog from './common/ConfirmDialog.vue'
import {
  APP_NAME,
  APP_SHORT_NAME,
  APP_VERSION,
  ONE_DAY_MS,
  RECENT_DAYS_THRESHOLD,
  TIME_GROUP_EARLIER,
  TIME_GROUP_ORDER,
  TIME_GROUP_RECENT,
  TIME_GROUP_TODAY,
  TIME_GROUP_YESTERDAY,
} from '../config'

const store = useChatStore()
const router = useRouter()

// 注入侧边栏折叠方法(用于移动端点击会话后自动折叠)
const toggleSidebar = inject<() => void>('toggleSidebar', () => {})

/** 上下文菜单预设尺寸(用于边界检测计算) */
const MENU_WIDTH = 160
const MENU_HEIGHT = 168
/** 视口边距预留(避免菜单贴边) */
const VIEWPORT_MARGIN = 8

/** 将 ISO 时间格式化为分组标签(今天/昨天/7天内/更早) */
function getTimeGroup(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return TIME_GROUP_EARLIER
  const now = new Date()
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  const ts = date.getTime()
  const diffMs = startOfToday - ts
  const diffDays = Math.floor(diffMs / ONE_DAY_MS)
  if (diffDays <= 0) return TIME_GROUP_TODAY
  if (diffDays === 1) return TIME_GROUP_YESTERDAY
  if (diffDays < RECENT_DAYS_THRESHOLD) return TIME_GROUP_RECENT
  return TIME_GROUP_EARLIER
}

const list = computed<Conversation[]>(() => store.conversations)

/** 按时间分组后的会话列表(顺序由 TIME_GROUP_ORDER 决定) */
const groupedConversations = computed(() => {
  const groups = {} as Record<string, Conversation[]>
  for (const key of TIME_GROUP_ORDER) {
    groups[key] = []
  }
  for (const item of list.value) {
    const group = getTimeGroup(item.updated_at)
    groups[group].push(item)
  }
  return groups
})

/** 当前打开的上下文菜单的会话 id */
const contextMenuId = ref<string | null>(null)
/** 上下文菜单位置(已做边界检测,确保不溢出视口) */
const menuPosition = ref({ x: 0, y: 0 })

/** 重命名弹窗相关 */
const renameId = ref<string | null>(null)
const renameTitle = ref('')
const renameInputRef = ref<HTMLInputElement | null>(null)

/** ConfirmDialog 实例引用 */
const confirmRef = ref<InstanceType<typeof ConfirmDialog> | null>(null)

async function handleNew() {
  await store.newConversation()
  // 新建会话后导航到对话页(用户可能在文档管理页点击新建)
  router.push('/')
  // 移动端:新建会话后自动折叠侧边栏
  if (window.innerWidth <= 768) {
    toggleSidebar()
  }
}

function handleSwitch(id: string) {
  store.switchConversation(id)
  closeContextMenu()
  // 切换会话后导航到对话页(用户可能在文档管理页点击会话)
  router.push('/')
  // 移动端:点击会话后自动折叠侧边栏
  if (window.innerWidth <= 768) {
    toggleSidebar()
  }
}

/** 导航链接点击后自动折叠侧边栏(移动端) */
function handleNavClick() {
  if (window.innerWidth <= 768) {
    toggleSidebar()
  }
}

/**
 * 删除会话(使用 ConfirmDialog 替代 window.confirm)
 */
async function handleDelete(id: string) {
  closeContextMenu()
  const ok = await confirmRef.value?.ask({
    title: '删除会话',
    message: '确定删除该会话?删除后无法恢复。',
    confirmText: '删除',
    danger: true,
  })
  if (ok) {
    await store.deleteConversation(id)
  }
}

function handleRename(id: string) {
  const conv = store.conversations.find((c) => c.id === id)
  if (conv) {
    renameId.value = id
    renameTitle.value = conv.title
    // 下一帧聚焦输入框,提升交互体验
    nextTick(() => renameInputRef.value?.focus())
  }
  closeContextMenu()
}

async function confirmRename() {
  if (renameId.value && renameTitle.value.trim()) {
    await store.renameConversation(renameId.value, renameTitle.value.trim())
  }
  renameId.value = null
  renameTitle.value = ''
}

function cancelRename() {
  renameId.value = null
  renameTitle.value = ''
}

async function handlePin(id: string) {
  await store.togglePinConversation(id)
  closeContextMenu()
}

/**
 * 打开上下文菜单,同时基于视口尺寸做边界检测
 * 避免菜单在右下角时溢出视口
 */
function openContextMenu(e: MouseEvent, id: string) {
  e.preventDefault()
  e.stopPropagation()
  contextMenuId.value = id
  const maxX = window.innerWidth - MENU_WIDTH - VIEWPORT_MARGIN
  const maxY = window.innerHeight - MENU_HEIGHT - VIEWPORT_MARGIN
  menuPosition.value = {
    x: Math.min(e.clientX, maxX),
    y: Math.min(e.clientY, maxY),
  }
}

function closeContextMenu() {
  contextMenuId.value = null
}

/**
 * 全局点击关闭菜单
 * 注意:必须挂在 document 上,点击页面任意位置(包括聊天区)都能关闭
 */
function handleDocumentClick(e: MouseEvent) {
  if (!contextMenuId.value) return
  const target = e.target as HTMLElement
  // 点击菜单内部不关闭(菜单内部点击会触发对应 action)
  if (target.closest('.conv-context-menu')) return
  // 点击更多按钮不关闭(更多按钮自己会切换)
  if (target.closest('.more-btn')) return
  closeContextMenu()
}

/** ESC 键关闭菜单/重命名弹窗 */
function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    if (renameId.value) {
      cancelRename()
    } else if (contextMenuId.value) {
      closeContextMenu()
    }
  }
}

onMounted(() => {
  document.addEventListener('click', handleDocumentClick, true)
  document.addEventListener('keydown', handleKeydown)
  // 首次挂载时主动加载会话列表(覆盖刷新文档页等场景,此时 store 可能还未初始化)
  if (store.conversations.length === 0) {
    void store.loadConversations()
  }
})

onBeforeUnmount(() => {
  document.removeEventListener('click', handleDocumentClick, true)
  document.removeEventListener('keydown', handleKeydown)
})
</script>

<template>
  <div class="sidebar-root">
    <!-- 顶部:logo + 新建按钮 -->
    <header class="sidebar-header">
      <div class="brand">
        <span class="brand-mark" aria-hidden="true">{{ APP_SHORT_NAME }}</span>
        <span class="brand-title">{{ APP_NAME }}</span>
      </div>
      <button
        class="new-btn"
        type="button"
        aria-label="新建会话"
        title="新建会话"
        @click="handleNew"
      >
        <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
          <path
            d="M12 5a1 1 0 0 1 1 1v5h5a1 1 0 1 1 0 2h-5v5a1 1 0 1 1-2 0v-5H6a1 1 0 1 1 0-2h5V6a1 1 0 0 1 1-1z"
            fill="currentColor"
          />
        </svg>
        <span>新建会话</span>
      </button>
      <router-link
        to="/documents"
        class="nav-link"
        title="文档管理"
        aria-label="跳转到文档管理页面"
        @click="handleNavClick"
      >
        <FileText :size="16" aria-hidden="true" />
        <span>文档管理</span>
      </router-link>
      <router-link
        to="/practice"
        class="nav-link"
        title="练习评估"
        aria-label="跳转到练习评估页面"
        @click="handleNavClick"
      >
        <GraduationCap :size="16" aria-hidden="true" />
        <span>练习评估</span>
      </router-link>
    </header>

    <!-- 会话列表(按时间分组) -->
    <nav class="conv-list" aria-label="会话列表">
      <p v-if="list.length === 0" class="empty">暂无会话</p>
      <template v-else>
        <div v-for="(items, group) in groupedConversations" :key="group" class="group">
          <p v-if="items.length > 0" class="group-label">{{ group }}</p>
          <ul v-if="items.length > 0" class="conv-ul" :aria-label="group">
            <li
              v-for="item in items"
              :key="item.id"
              class="conv-item"
              :class="{ active: store.currentConversationId === item.id }"
              :title="item.title"
              :aria-current="store.currentConversationId === item.id ? 'true' : undefined"
              tabindex="0"
              @click="handleSwitch(item.id)"
              @keydown.enter="handleSwitch(item.id)"
              @contextmenu="openContextMenu($event, item.id)"
            >
              <div class="conv-main">
                <p class="conv-title">
                  <svg
                    v-if="item.pinned"
                    class="pin-icon"
                    viewBox="0 0 24 24"
                    width="14"
                    height="14"
                    aria-hidden="true"
                  >
                    <title>已置顶</title>
                    <path
                      d="M16 12V4h1V2H7v2h1v8l-2 2v2h5.2v6h1.6v-6H18v-2l-2-2z"
                      fill="currentColor"
                    />
                  </svg>
                  {{ item.title }}
                </p>
              </div>
              <button
                class="more-btn"
                type="button"
                :title="`更多操作 - ${item.title}`"
                :aria-label="`更多操作 - ${item.title}`"
                @click.stop="openContextMenu($event, item.id)"
              >
                <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
                  <path
                    d="M12 8a2 2 0 1 0 0-4 2 2 0 0 0 0 4zm0 6a2 2 0 1 0 0-4 2 2 0 0 0 0 4zm0 6a2 2 0 1 0 0-4 2 2 0 0 0 0 4z"
                    fill="currentColor"
                  />
                </svg>
              </button>
            </li>
          </ul>
        </div>
      </template>
    </nav>

    <!-- 底部 -->
    <footer class="sidebar-footer">
      <span>{{ APP_NAME }} v{{ APP_VERSION }}</span>
    </footer>

    <!-- 上下文菜单(teleport 到 body 避免被父级 overflow 裁切) -->
    <teleport to="body">
      <div
        v-if="contextMenuId"
        class="conv-context-menu"
        role="menu"
        :style="{ left: menuPosition.x + 'px', top: menuPosition.y + 'px' }"
        @click.stop
      >
        <button class="menu-item" type="button" role="menuitem" @click="handleRename(contextMenuId)">
          <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
            <path
              d="M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25zM20.71 7.04a1 1 0 0 0 0-1.41l-2.34-2.34a1 1 0 0 0-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83z"
              fill="currentColor"
            />
          </svg>
          重命名
        </button>
        <button class="menu-item" type="button" role="menuitem" @click="handlePin(contextMenuId)">
          <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
            <path
              d="M12 2L9 9l-7 1 5 5-1 7 6-3 6 3-1-7 5-5-7-1z"
              fill="currentColor"
            />
          </svg>
          {{ list.find((c) => c.id === contextMenuId)?.pinned ? '取消置顶' : '置顶' }}
        </button>
        <div class="menu-divider" role="separator"></div>
        <button
          class="menu-item danger"
          type="button"
          role="menuitem"
          @click="handleDelete(contextMenuId)"
        >
          <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
            <path
              d="M6 7h12v1H6V7zm1.5 2h9l-.6 9.2a1 1 0 0 1-1 .8H9.1a1 1 0 0 1-1-.8L7.5 9zM10 5h4l.5 1H9.5l.5-1zm-3 0h6v1H7V5z"
              fill="currentColor"
            />
          </svg>
          删除
        </button>
      </div>
    </teleport>

    <!-- 重命名弹窗 -->
    <div v-if="renameId" class="modal-overlay" @click.self="cancelRename">
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="rename-title">
        <h3 id="rename-title">重命名会话</h3>
        <input
          ref="renameInputRef"
          v-model="renameTitle"
          type="text"
          class="modal-input"
          placeholder="输入新标题"
          maxlength="100"
          aria-label="会话标题"
          @keyup.enter="confirmRename"
          @keyup.escape="cancelRename"
        />
        <div class="modal-actions">
          <button class="btn-cancel" type="button" @click="cancelRename">取消</button>
          <button
            class="btn-confirm"
            type="button"
            :disabled="!renameTitle.trim()"
            @click="confirmRename"
          >
            确定
          </button>
        </div>
      </div>
    </div>

    <!-- 全局确认对话框 -->
    <ConfirmDialog ref="confirmRef" />
  </div>
</template>

<style scoped>
.sidebar-root {
  display: flex;
  flex-direction: column;
  height: 100%;
  /* 宽度由父容器(AppLayout 的 aside)控制,这里填满 100% */
  width: 100%;
  min-width: 0;
  background: var(--color-sidebar-bg);
  border-right: 1px solid var(--color-border);
  overflow: hidden;
}

.sidebar-header {
  flex: 0 0 auto;
  padding: 14px 14px 10px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 4px 0;
}

.brand-mark {
  width: 26px;
  height: 26px;
  border-radius: var(--radius-sm);
  background: var(--color-primary);
  color: #fff;
  font-weight: 700;
  font-size: 15px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.brand-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--color-text-primary);
  letter-spacing: 0.5px;
}

.new-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  height: 36px;
  border: 1px solid var(--color-border);
  background: var(--color-bg);
  color: var(--color-primary);
  border-radius: var(--radius-md);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}

.new-btn:hover {
  background: var(--color-user-bubble);
  border-color: var(--color-primary);
}

.nav-link {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  height: 36px;
  border: 1px solid var(--color-border);
  background: var(--color-bg);
  color: var(--color-text-secondary);
  border-radius: var(--radius-md);
  font-size: 13px;
  font-weight: 500;
  text-decoration: none;
  cursor: pointer;
  transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}

.nav-link:hover {
  background: var(--color-user-bubble);
  border-color: var(--color-primary);
  color: var(--color-primary);
}

.nav-link.router-link-active {
  background: var(--color-user-bubble);
  border-color: var(--color-primary);
  color: var(--color-primary);
}

.conv-list {
  flex: 1 1 auto;
  overflow-y: auto;
  padding: 6px 8px;
}

.group {
  margin-bottom: 8px;
}

.group-label {
  font-size: 12px;
  color: var(--color-text-secondary);
  padding: 4px 10px;
  margin: 0;
}

.conv-ul {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 0;
  margin: 0;
}

.conv-item {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  cursor: pointer;
  transition: background 0.12s ease;
  position: relative;
  outline: none;
}

.conv-item:hover,
.conv-item:focus-visible {
  background: var(--color-hover);
}

.conv-item.active {
  background: var(--color-active);
}

.conv-main {
  flex: 1 1 auto;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.conv-title {
  font-size: 14px;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  margin: 0;
}

.more-btn {
  flex: 0 0 auto;
  width: 24px;
  height: 24px;
  border: none;
  background: transparent;
  color: var(--color-text-secondary);
  border-radius: var(--radius-sm);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: opacity 0.12s ease, background 0.12s ease, color 0.12s ease;
}

.conv-item:hover .more-btn,
.conv-item:focus-within .more-btn {
  opacity: 1;
}

.more-btn:hover {
  background: var(--color-border);
  color: var(--color-text-primary);
}

.pin-icon {
  flex-shrink: 0;
  margin-right: 4px;
  color: var(--color-primary);
}

.empty {
  text-align: center;
  color: var(--color-text-secondary);
  font-size: 13px;
  padding: 32px 0;
}

.sidebar-footer {
  flex: 0 0 auto;
  padding: 10px 14px;
  border-top: 1px solid var(--color-border);
  font-size: 11px;
  color: var(--color-text-secondary);
}

/* 重命名弹窗 */
.modal-overlay {
  position: fixed;
  inset: 0;
  z-index: 2000;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  align-items: center;
  justify-content: center;
}

.modal {
  background: var(--color-bg, #fff);
  border-radius: var(--radius-md, 6px);
  padding: 20px;
  min-width: 320px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2);
}

.modal h3 {
  margin: 0 0 16px;
  font-size: 16px;
  color: var(--color-text-primary, #1d2129);
}

.modal-input {
  width: 100%;
  padding: 8px 12px;
  border: 1px solid var(--color-border, #e5e6eb);
  border-radius: var(--radius-sm, 4px);
  font-size: 14px;
  outline: none;
  margin-bottom: 16px;
  box-sizing: border-box;
  background: var(--color-bg, #fff);
  color: var(--color-text-primary, #1d2129);
}

.modal-input:focus {
  border-color: var(--color-primary);
}

.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.btn-cancel,
.btn-confirm {
  padding: 6px 16px;
  border: 1px solid var(--color-border, #e5e6eb);
  border-radius: var(--radius-sm, 4px);
  font-size: 13px;
  cursor: pointer;
  transition: background 0.12s ease;
}

.btn-cancel {
  background: var(--color-bg, #fff);
  color: var(--color-text-primary, #1d2129);
}

.btn-cancel:hover {
  background: var(--color-hover, #f2f3f5);
}

.btn-confirm {
  background: var(--color-primary);
  color: #fff;
  border-color: var(--color-primary);
}

.btn-confirm:hover:not(:disabled) {
  background: var(--color-primary-dark, #0052d9);
}

.btn-confirm:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>

<!-- 非 scoped:teleport 到 body 的菜单元素不受 scoped 属性选择器约束 -->
<style>
.conv-context-menu {
  position: fixed;
  z-index: 3000;
  background: var(--color-bg, #fff);
  border: 1px solid var(--color-border, #e5e6eb);
  border-radius: var(--radius-md, 6px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  padding: 4px 0;
  min-width: 140px;
}

.conv-context-menu .menu-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 12px;
  border: none;
  background: transparent;
  color: var(--color-text-primary, #1d2129);
  font-size: 13px;
  cursor: pointer;
  transition: background 0.12s ease;
}

.conv-context-menu .menu-item:hover {
  background: var(--color-hover, #f2f3f5);
}

.conv-context-menu .menu-item.danger {
  color: var(--color-danger, #f53f3f);
}

.conv-context-menu .menu-item.danger:hover {
  background: var(--color-danger-bg, #fee);
}

.conv-context-menu .menu-divider {
  height: 1px;
  background: var(--color-border, #e5e6eb);
  margin: 4px 0;
}
</style>
