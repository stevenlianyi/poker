<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { MessageSquare, Send, X } from 'lucide-vue-next'

import type { ChatMessage } from '../../types'

/**
 * 聊天（05 §4.8）。
 *
 * 桌面右栏固定、手机底部抽屉；200 字上限；系统播报与玩家消息不同底色；
 * 聚焦输入框时（data-chat-panel）静音出牌与聊天提示（05 §4.8、08 §5）。
 */
const props = withDefaults(
  defineProps<{
    messages: ChatMessage[]
    connected?: boolean
    selfLoginId?: string
    /** 手机抽屉是否展开；桌面栏常驻 */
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
const listRefs = ref<HTMLElement[]>([])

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
    for (const list of listRefs.value) {
      if (list) list.scrollTop = list.scrollHeight
    }
  })
}

watch(
  () => [props.messages.length, props.open] as const,
  () => scrollToBottom(),
  { immediate: true }
)

function setListRef(element: unknown, index: number): void {
  if (element instanceof HTMLElement) listRefs.value[index] = element
}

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
  <div
    v-for="(variant, index) in ['desktop', 'mobile']"
    :key="variant"
    :class="
      variant === 'desktop'
        ? 'chat-desktop hidden lg:flex'
        : open
          ? 'chat-mobile lg:hidden'
          : 'hidden'
    "
    @click.self="variant === 'mobile' ? emit('close') : undefined"
  >
    <section
      class="chat-panel"
      :class="variant === 'mobile' ? 'chat-panel-mobile' : ''"
      role="region"
      aria-label="聊天"
      data-chat-panel
    >
      <header class="flex items-center gap-2 border-b border-gold-400/12 px-3 py-2">
        <MessageSquare class="h-3.5 w-3.5 text-gold-300" />
        <span class="flex-1 text-[12px] font-medium text-cream-100">聊天</span>
        <span class="text-[10px] text-ink-300/50">{{ messages.length }} 条</span>
        <button
          v-if="variant === 'mobile'"
          type="button"
          class="rounded-lg p-1 text-ink-300/70 hover:text-cream-100"
          aria-label="关闭聊天"
          @click="emit('close')"
        >
          <X class="h-4 w-4" />
        </button>
      </header>

      <div
        :ref="(element) => setListRef(element, index)"
        class="chat-list"
        role="log"
        aria-live="polite"
      >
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
          <p v-if="!isSystem(message)" class="chat-meta">
            <span class="truncate">{{ isMine(message) ? '我' : message.user_name || '牌友' }}</span>
            <span class="shrink-0 text-ink-300/40">{{ timeText(message) }}</span>
          </p>
          <p v-else class="chat-meta">
            <span class="shrink-0 text-gold-400/80">系统播报</span>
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
