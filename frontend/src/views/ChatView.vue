<script setup lang="ts">
import { onMounted } from 'vue'
import AppLayout from '../components/AppLayout.vue'
import ChatHeader from '../components/ChatHeader.vue'
import MessageList from '../components/MessageList.vue'
import ChatInput from '../components/ChatInput.vue'
import { useChatStore } from '../stores/chat'

const store = useChatStore()

function handleSend(content: string) {
  store.sendMessage(content)
}

function handleStop() {
  store.stopGeneration()
}

function handleRegenerate() {
  store.regenerate()
}

onMounted(async () => {
  // 模型列表与会话列表互不依赖,并行加载减半首屏等待时间
  await Promise.all([store.initModels(), store.loadConversations()])
})
</script>

<template>
  <AppLayout>
    <div class="chat-main">
      <ChatHeader />
      <MessageList @regenerate="handleRegenerate" />
      <ChatInput @send="handleSend" @stop="handleStop" />
    </div>
  </AppLayout>
</template>

<style scoped>
.chat-main {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
  height: 100%;
}
</style>
