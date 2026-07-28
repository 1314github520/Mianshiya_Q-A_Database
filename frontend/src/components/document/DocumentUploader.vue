<script setup lang="ts">
import { ref } from 'vue'
import { Upload, Loader2, FileText } from 'lucide-vue-next'
import { useDocumentStore } from '../../stores/document'
import { ALLOWED_EXTENSIONS, MAX_UPLOAD_SIZE_MB } from '../../config'

const documentStore = useDocumentStore()
const isDragging = ref(false)
/** 上传阶段进度(0-100),仅反映 HTTP 字节流传输,不含后端处理 */
const uploadProgress = ref(0)
/** 当前阶段:idle 空闲 | uploading HTTP上传中 | processing 后端解析中 */
const stage = ref<'idle' | 'uploading' | 'processing'>('idle')
/** 当前正在处理的文件名(用于显示) */
const currentFileName = ref('')
const errorMsg = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

interface Emits {
  (e: 'uploaded'): void
  (e: 'error', message: string): void
}
const emit = defineEmits<Emits>()

/** 校验文件类型与大小,返回错误消息或 null */
function validateFile(file: File): string | null {
  const dotIdx = file.name.lastIndexOf('.')
  const ext = dotIdx >= 0 ? file.name.slice(dotIdx).toLowerCase() : ''
  if (!ALLOWED_EXTENSIONS.includes(ext as (typeof ALLOWED_EXTENSIONS)[number])) {
    return `不支持的文件类型: ${ext || '(无)'}，仅支持 ${ALLOWED_EXTENSIONS.join(', ')}`
  }
  if (file.size > MAX_UPLOAD_SIZE_MB * 1024 * 1024) {
    return `文件大小超过限制 ${MAX_UPLOAD_SIZE_MB}MB`
  }
  return null
}

/** 处理选中的文件:校验 → HTTP上传 → 等待后端解析 → 通知父组件 */
async function handleFile(file: File): Promise<void> {
  errorMsg.value = ''
  const err = validateFile(file)
  if (err) {
    errorMsg.value = err
    emit('error', err)
    return
  }

  currentFileName.value = file.name
  // 阶段一:HTTP 上传中(字节流传输,小文件很快完成)
  stage.value = 'uploading'
  uploadProgress.value = 0

  try {
    await documentStore.uploadDocument(file, (p) => {
      uploadProgress.value = p
      // HTTP 字节流发送完成(loaded === total)时,切换到后端解析阶段
      // 此时请求体已发送完毕,但后端仍在处理(解析/切块/向量化),HTTP 响应尚未返回
      if (p >= 100) {
        stage.value = 'processing'
      }
    })
    // uploadDocument 返回 = 后端处理完成 + 列表已刷新
    emit('uploaded')
  } catch (e) {
    const msg = e instanceof Error ? e.message : '上传失败'
    errorMsg.value = msg
    emit('error', msg)
  } finally {
    stage.value = 'idle'
    uploadProgress.value = 0
    currentFileName.value = ''
  }
}

function onDrop(e: DragEvent): void {
  isDragging.value = false
  const files = Array.from(e.dataTransfer?.files ?? [])
  if (files.length === 0) return
  // 多文件时提示并仅上传第一个,避免静默忽略让用户困惑
  if (files.length > 1) {
    errorMsg.value = `暂仅支持单文件上传,已选取「${files[0].name}」`
  }
  void handleFile(files[0])
}

function onDragOver(): void {
  isDragging.value = true
}

function onDragLeave(): void {
  isDragging.value = false
}

function onChange(e: Event): void {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (file) {
    void handleFile(file)
  }
  target.value = ''
}

function pickFile(): void {
  fileInput.value?.click()
}
</script>

<template>
  <div class="document-uploader">
    <div
      class="drop-zone"
      :class="{
        dragging: isDragging,
        busy: stage !== 'idle',
      }"
      @click="stage === 'idle' && pickFile()"
      @drop.prevent="onDrop"
      @dragover.prevent="onDragOver"
      @dragleave.prevent="onDragLeave"
    >
      <input
        ref="fileInput"
        type="file"
        class="file-input"
        :accept="ALLOWED_EXTENSIONS.join(',')"
        @change="onChange"
      />
      <!-- 空闲态:上传入口 -->
      <template v-if="stage === 'idle'">
        <Upload class="upload-icon" :size="32" />
        <p class="drop-text">点击或拖拽题库文件到此处上传</p>
        <p class="drop-hint">支持 {{ ALLOWED_EXTENSIONS.join(' / ') }}，单文件 ≤ {{ MAX_UPLOAD_SIZE_MB }}MB</p>
        <p class="drop-format-hint">格式:Q: 题目信息  A: 答案(一个文件可含多道题)</p>
        <p class="drop-extra-hint">PDF/Word 文档需包含上述 Q:/A: 格式文本,将自动提取并解析</p>
      </template>
      <!-- 上传中:HTTP 字节流传输进度 -->
      <template v-else-if="stage === 'uploading'">
        <Loader2 class="upload-icon spinning" :size="32" />
        <p class="drop-text">上传中 {{ uploadProgress }}%</p>
        <p class="drop-hint">正在发送文件到服务器...</p>
      </template>
      <!-- 解析中:后端处理(解析/切块/向量化) -->
      <template v-else>
        <FileText class="upload-icon parsing" :size="32" />
        <p class="drop-text">解析文档中...</p>
        <p class="drop-hint">{{ currentFileName }}</p>
        <p class="drop-sub-hint">正在解析、切块、向量化,请稍候</p>
      </template>
    </div>
    <!-- 进度条:uploading 阶段显示 HTTP 进度,processing 阶段显示不确定动画 -->
    <div v-if="stage === 'uploading'" class="progress-bar">
      <div class="progress-fill" :style="{ width: uploadProgress + '%' }"></div>
    </div>
    <div v-else-if="stage === 'processing'" class="progress-bar indeterminate">
      <div class="progress-fill-indeterminate"></div>
    </div>
    <!-- 错误提示 -->
    <p v-if="errorMsg" class="error-msg">{{ errorMsg }}</p>
  </div>
</template>

<style scoped>
.document-uploader {
  width: 100%;
}

.drop-zone {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 32px 20px;
  border: 2px dashed var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-sidebar-bg);
  cursor: pointer;
  transition: border-color 0.2s, background 0.2s;
  text-align: center;
}

.drop-zone:hover {
  border-color: var(--color-primary);
  background: var(--color-user-bubble);
}

.drop-zone.dragging {
  border-color: var(--color-primary);
  background: var(--color-user-bubble);
}

/* busy 状态禁用点击,避免重复上传 */
.drop-zone.busy {
  cursor: default;
  pointer-events: none;
  border-color: var(--color-primary);
  background: var(--color-user-bubble);
}

.file-input {
  display: none;
}

.upload-icon {
  color: var(--color-text-secondary);
  transition: color 0.2s;
}

.drop-zone:hover .upload-icon,
.drop-zone.dragging .upload-icon,
.drop-zone.busy .upload-icon {
  color: var(--color-primary);
}

.upload-icon.spinning {
  animation: spin 1s linear infinite;
}

/* 解析中图标呼吸效果 */
.upload-icon.parsing {
  color: var(--color-warning, #f59e0b);
  animation: pulse 1.5s ease-in-out infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

@keyframes pulse {
  0%, 100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.6;
    transform: scale(1.1);
  }
}

.drop-text {
  font-size: 14px;
  color: var(--color-text-primary);
  font-weight: 500;
}

.drop-hint {
  font-size: 12px;
  color: var(--color-text-secondary);
  max-width: 240px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.drop-sub-hint {
  font-size: 11px;
  color: var(--color-text-secondary);
  opacity: 0.7;
}

/* 题库格式提示:用等宽字体 + 浅色背景突出格式示例 */
.drop-format-hint {
  margin-top: 4px;
  padding: 4px 8px;
  font-size: 11px;
  font-family: 'Consolas', 'Monaco', 'Courier New', monospace;
  color: var(--color-text-secondary);
  background: var(--color-user-bubble);
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
}

/* PDF/Word 补充提示 */
.drop-extra-hint {
  margin-top: 2px;
  font-size: 11px;
  color: var(--color-text-secondary);
  opacity: 0.7;
  max-width: 280px;
}

/* ===== 进度条:上传阶段(确定进度) ===== */
.progress-bar {
  width: 100%;
  height: 4px;
  background: var(--color-border);
  border-radius: var(--radius-sm);
  overflow: hidden;
  margin-top: 10px;
  position: relative;
}

.progress-fill {
  height: 100%;
  background: var(--color-primary);
  border-radius: var(--radius-sm);
  transition: width 0.2s ease;
}

/* ===== 进度条:解析阶段(不确定进度,循环动画) ===== */
.progress-bar.indeterminate {
  background: var(--color-border);
}

.progress-fill-indeterminate {
  position: absolute;
  height: 100%;
  width: 40%;
  background: var(--color-warning, #f59e0b);
  border-radius: var(--radius-sm);
  animation: indeterminate-slide 1.5s ease-in-out infinite;
}

@keyframes indeterminate-slide {
  0% {
    left: -40%;
  }
  100% {
    left: 100%;
  }
}

/* ===== 错误提示 ===== */
.error-msg {
  margin-top: 8px;
  font-size: 12px;
  color: var(--color-danger);
}
</style>
