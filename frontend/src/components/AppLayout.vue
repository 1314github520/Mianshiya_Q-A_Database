<script setup lang="ts">
import { onBeforeUnmount, provide, ref, watch } from 'vue'
import ConversationSidebar from './ConversationSidebar.vue'

// ===== 侧边栏折叠状态 =====
// 支持外部传入初始状态(父组件 DocumentsView 管理自己的状态)
const props = withDefaults(defineProps<{
  /** 初始折叠状态,默认移动端折叠 */
  initialCollapsed?: boolean
}>(), {
  initialCollapsed: typeof window !== 'undefined' && window.innerWidth <= 768,
})

const emit = defineEmits<{
  (e: 'update:collapsed', val: boolean): void
}>()

const collapsed = ref(props.initialCollapsed)

// 同步外部状态变化(当父组件 DocumentsView 切换状态时)
watch(() => props.initialCollapsed, (val) => {
  collapsed.value = val
})

/** 切换侧边栏折叠状态,并通知父组件 */
function toggleSidebar() {
  collapsed.value = !collapsed.value
  emit('update:collapsed', collapsed.value)
}

// ===== 侧边栏宽度拖拽 =====
/** 最小/最大宽度(px) */
const MIN_WIDTH = 200
const MAX_WIDTH = 480
/** localStorage 持久化 key */
const LS_KEY_WIDTH = 'layout.sidebarWidth'
/** 默认宽度(与 style.css 的 --sidebar-width 保持一致) */
const DEFAULT_WIDTH = 270

/** 安全读取 localStorage 数值 */
function lsGetWidth(): number | null {
  try {
    const raw = localStorage.getItem(LS_KEY_WIDTH)
    if (!raw) return null
    const n = Number(raw)
    return Number.isFinite(n) && n >= MIN_WIDTH && n <= MAX_WIDTH ? n : null
  } catch {
    return null
  }
}

/** 安全写入 localStorage */
function lsSetWidth(v: number): void {
  try {
    localStorage.setItem(LS_KEY_WIDTH, String(v))
  } catch {
    // 隐私模式或配额耗尽,忽略
  }
}

/** 当前侧边栏宽度(px),从 localStorage 恢复或使用默认值 */
const sidebarWidth = ref<number>(lsGetWidth() ?? DEFAULT_WIDTH)

/** 是否正在拖拽(用于禁用过渡动画 + 全局 user-select) */
const isResizing = ref(false)

/** 拖拽起始状态记录 */
interface DragState {
  startX: number
  startWidth: number
}
let dragState: DragState | null = null

/** 开始拖拽:记录起始坐标与宽度,绑定全局移动/松开事件 */
function onResizeStart(e: MouseEvent) {
  // 折叠状态下不允许拖拽
  if (collapsed.value) return
  // 阻止默认行为(避免选中文本、触发点击)
  e.preventDefault()
  e.stopPropagation()

  isResizing.value = true
  dragState = {
    startX: e.clientX,
    startWidth: sidebarWidth.value,
  }

  document.addEventListener('mousemove', onResizeMove)
  document.addEventListener('mouseup', onResizeEnd)
}

/** 拖拽移动:根据鼠标位移计算新宽度,并 clamp 到 [MIN, MAX] */
function onResizeMove(e: MouseEvent) {
  if (!dragState) return
  const delta = e.clientX - dragState.startX
  const newWidth = dragState.startWidth + delta
  // clamp 到合法范围
  sidebarWidth.value = Math.max(MIN_WIDTH, Math.min(MAX_WIDTH, newWidth))
}

/** 结束拖拽:解绑事件,持久化宽度 */
function onResizeEnd() {
  if (dragState) {
    dragState = null
    lsSetWidth(sidebarWidth.value)
  }
  isResizing.value = false
  document.removeEventListener('mousemove', onResizeMove)
  document.removeEventListener('mouseup', onResizeEnd)
}

/** 双击手柄:重置为默认宽度 */
function onResizeDoubleClick() {
  if (collapsed.value) return
  sidebarWidth.value = DEFAULT_WIDTH
  lsSetWidth(DEFAULT_WIDTH)
}

onBeforeUnmount(() => {
  // 组件卸载时清理可能残留的事件监听(防止内存泄漏)
  document.removeEventListener('mousemove', onResizeMove)
  document.removeEventListener('mouseup', onResizeEnd)
})

/** 通过 provide 向子组件暴露折叠状态与切换方法 */
provide('sidebarCollapsed', collapsed)
provide('toggleSidebar', toggleSidebar)
</script>

<template>
  <div
    class="app-layout"
    :class="{ resizing: isResizing }"
  >
    <aside
      class="sidebar"
      :class="{ collapsed }"
      :style="{ width: collapsed ? undefined : sidebarWidth + 'px' }"
    >
      <ConversationSidebar />
    </aside>
    <!-- 移动端遮罩层:点击关闭侧边栏(桌面端通过 CSS 隐藏) -->
    <div
      class="sidebar-overlay"
      :class="{ hidden: collapsed }"
      @click="toggleSidebar"
    ></div>
    <!-- 拖拽手柄:位于 sidebar 右边缘,4px 宽,折叠时隐藏 -->
    <div
      v-if="!collapsed"
      class="resizer"
      :class="{ active: isResizing }"
      role="separator"
      aria-orientation="vertical"
      aria-label="拖拽调整侧边栏宽度"
      title="拖拽调整宽度,双击重置"
      @mousedown="onResizeStart"
      @dblclick="onResizeDoubleClick"
    ></div>
    <main class="main">
      <div class="main-content">
        <slot />
      </div>
    </main>
  </div>
</template>

<style scoped>
.app-layout {
  display: flex;
  height: 100vh;
  width: 100%;
  overflow: hidden;
  background: var(--color-bg);
}

/* 拖拽进行中:禁用全局文本选中,避免拖拽时选中文本 */
.app-layout.resizing {
  cursor: col-resize;
  user-select: none;
}

.sidebar {
  flex: 0 0 auto;
  overflow: hidden;
  /* 拖拽时禁用过渡动画,避免卡顿;非拖拽时保留折叠/展开动画 */
  transition: width 0.22s ease;
}

/* 拖拽中禁用过渡 */
.app-layout.resizing .sidebar {
  transition: none;
}

.sidebar.collapsed {
  width: 0 !important;
  transition: width 0.22s ease;
}

/* 拖拽手柄 */
.resizer {
  flex: 0 0 auto;
  width: 4px;
  cursor: col-resize;
  background: transparent;
  position: relative;
  z-index: 10;
  transition: background 0.15s ease;
}

/* 手柄中间视觉指示线(默认很淡,hover 时变明显) */
.resizer::after {
  content: '';
  position: absolute;
  top: 0;
  bottom: 0;
  left: 1px;
  width: 2px;
  background: var(--color-border);
  opacity: 0;
  transition: opacity 0.15s ease, background 0.15s ease;
}

.resizer:hover::after,
.resizer.active::after {
  opacity: 1;
}

.resizer:hover::after {
  background: var(--color-primary);
}

.resizer.active::after {
  background: var(--color-primary);
  opacity: 0.8;
}

.resizer:hover,
.resizer.active {
  /* 扩大可点击区域,便于精准拖拽 */
  background: rgba(77, 107, 254, 0.08);
}

.main {
  flex: 1 1 auto;
  position: relative;
  min-width: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.main-content {
  flex: 1 1 auto;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

/* ===== 遮罩层:默认隐藏,仅移动端显示 ===== */
.sidebar-overlay {
  display: none;
}

/* ===== 移动端:侧边栏改为覆盖式抽屉 ===== */
@media (max-width: 768px) {
  /* 移动端显示遮罩层 */
  .sidebar-overlay {
    display: block;
  }

  .sidebar {
    position: fixed;
    top: 0;
    left: 0;
    bottom: 0;
    z-index: 1000;
    width: 280px !important;
    box-shadow: 2px 0 12px rgba(0, 0, 0, 0.15);
    transition: transform 0.25s ease;
  }

  .sidebar.collapsed {
    transform: translateX(-100%);
    width: 280px !important;
  }

  /* 移动端隐藏拖拽手柄 */
  .resizer {
    display: none;
  }

  /* 遮罩层:侧边栏展开时显示,点击关闭 */
  .sidebar-overlay {
    position: fixed;
    inset: 0;
    z-index: 999;
    background: rgba(0, 0, 0, 0.35);
    opacity: 1;
    transition: opacity 0.25s ease;
  }

  .sidebar-overlay.hidden {
    opacity: 0;
    pointer-events: none;
  }
}
</style>
