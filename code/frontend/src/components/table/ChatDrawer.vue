<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { MessageSquare, Send, X } from 'lucide-vue-next'

import type { ChatMessage } from '../../types'

/**
 * 聊天浮层抽屉（05 §4.8）。
 *
 * 桌面为右侧浮层（`fixed` 右缘 320–360px + 半透明遮罩，入口在顶栏），**不占右栏、
 * 不挤压毡面**：开关前后毡面宽度不变；手机沿用同一抽屉（底部对齐由 CSS 降级）。
 * 200 字上限；系统播报与玩家消息不同底色；聚焦输入框时静音出牌与聊天提示。
 */
const props = withDefaults(
  defineProps<{
    messages: ChatMessage[]
    connected?: boolean
    selfLoginId?: string
    /** 抽屉是否展开 */
    open?: boolean
  }>(),
  { connected: true, selfLoginId: '', open: false }
)

const emit = defineEmits<{
  (event: 'close'): void
  (event: 'send', content: string): void
}>()

const CHAT_MAX = 200

const draft = ref('')
const listRef = ref<HTMLElement | null>(null)

const canSend = computed(
  () => props.connected && draft.value.trim().length > 0 && draft.value.length <= CHAT_MAX
)

function isSystem(message: ChatMessage): boolean {
  return !message.login_id || message.kind === 'system'
}

function isMine(message: ChatMessage): boolean {
  return Boolean(props.selfLoginId) && message.login_id === props.selfLoginId
}

function timeText(message: ChatMessage): string {
  const value = message.created_at
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

function scrollToBottom(): void {
  void nextTick(() => {
    const list = listRef.value
    if (list) list.scrollTop = list.scrollHeight
  })
}

watch(
  () => [props.messages.length, props.open] as const,
  () => scrollToBottom(),
  { immediate: true }
)

function send(): void {
  if (!canSend.value) return
  emit('send', draft.value.trim())
  draft.value = ''
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    send()
    return
  }
  if (event.key === 'Escape') emit('close')
}
</script>

<template>
  <div v-if="open" class="chat-overlay" @click.self="emit('close')">
    <section class="chat-panel chat-panel-drawer" role="region" aria-label="聊天" data-chat-panel>
      <header class="flex items-center gap-2 border-b border-gold-400/12 px-3 py-2">
        <MessageSquare class="h-3.5 w-3.5 text-gold-300" />
        <span class="flex-1 text-[12px] font-medium text-cream-100">聊天</span>
        <span class="text-[10px] text-ink-300/50">{{ messages.length }} 条</span>
        <button
          type="button"
          class="rounded-lg p-1 text-ink-300/70 hover:text-cream-100"
          aria-label="关闭聊天"
          @click="emit('close')"
        >
          <X class="h-4 w-4" />
        </button>
      </header>

      <div ref="listRef" class="chat-list" role="log" aria-live="polite">
        <p v-if="!messages.length" class="px-3 py-6 text-center text-[11px] text-ink-300/45">
          还没有消息，打个招呼吧
        </p>
        <div
          v-for="message in messages"
          :key="message.id"
          class="chat-item"
          :class="
            isSystem(message)
              ? 'chat-item-system'
              : isMine(message)
                ? 'chat-item-mine'
                : 'chat-item-other'
          "
        >
          <p class="chat-meta">
            <span class="truncate">{{ isSystem(message) ? '系统播报' : isMine(message) ? '我' : message.user_name || '牌友' }}</span>
            <span class="shrink-0 text-ink-300/40">{{ timeText(message) }}</span>
          </p>
          <p class="chat-content">{{ message.content }}</p>
        </div>
      </div>

      <div class="chat-input">
        <textarea
          v-model="draft"
          class="field min-h-[38px] resize-none py-2 text-[13px]"
          rows="1"
          :maxlength="CHAT_MAX"
          :placeholder="connected ? '说点什么…（Enter 发送）' : '连接已断开'"
          :disabled="!connected"
          :aria-label="`聊天输入，最多 ${CHAT_MAX} 字`"
          @keydown="onKeydown"
        />
        <div class="mt-1 flex items-center justify-between gap-2">
          <span class="text-[10px]" :class="draft.length > CHAT_MAX ? 'text-vermilion-400' : 'text-ink-300/45'">
            {{ draft.length }}/{{ CHAT_MAX }}
          </span>
          <button
            type="button"
            class="btn-gold flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-[12px] font-medium"
            :disabled="!canSend"
            @click="send"
          >
            <Send class="h-3 w-3" />
            发送
          </button>
        </div>
      </div>
    </section>
  </div>
</template>
