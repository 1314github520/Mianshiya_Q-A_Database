<script setup lang="ts">
import { ref } from 'vue'
import { BookOpen, ChevronDown, ChevronUp } from 'lucide-vue-next'
import type { Source } from '../../types'
import SourceItem from './SourceItem.vue'

interface Props {
  sources: Source[]
}
defineProps<Props>()

/** 列表是否折叠 */
const collapsed = ref(false)

/** 切换列表折叠状态 */
function toggleCollapse(): void {
  collapsed.value = !collapsed.value
}
</script>

<template>
  <div v-if="sources.length > 0" class="source-list">
    <div class="source-list-header" @click="toggleCollapse">
      <BookOpen class="header-icon" :size="16" />
      <span class="header-title">引用来源 ({{ sources.length }})</span>
      <ChevronDown v-if="collapsed" class="header-chevron" :size="16" />
      <ChevronUp v-else class="header-chevron" :size="16" />
    </div>
    <div v-if="!collapsed" class="source-list-body">
      <SourceItem
        v-for="(source, idx) in sources"
        :key="source.doc_id + '-' + idx"
        :source="source"
      />
    </div>
  </div>
</template>

<style scoped>
.source-list {
  margin-top: 8px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-sidebar-bg);
  box-shadow: var(--shadow-sm);
  overflow: hidden;
}

.source-list-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  cursor: pointer;
  font-size: 13px;
  color: var(--color-text-secondary);
  background: var(--color-sidebar-bg);
  transition: background 0.15s, color 0.15s;
}

.source-list-header:hover {
  background: var(--color-hover);
  color: var(--color-primary);
}

.header-icon {
  flex-shrink: 0;
}

.header-title {
  flex: 1;
  font-weight: 500;
}

.header-chevron {
  flex-shrink: 0;
}

.source-list-body {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px;
  border-top: 1px solid var(--color-border);
}
</style>
