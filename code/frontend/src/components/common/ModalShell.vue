<script setup lang="ts">
import { onBeforeUnmount, watch } from 'vue'
import { X } from 'lucide-vue-next'

/**
 * 弹层外壳（05 §6.5：Esc 关闭、焦点可见）。
 * 手机贴底、桌面居中；内容超高时内部滚动，不撑破视口。
 */
const props = withDefaults(
  defineProps<{
    open: boolean
    title: string
    subtitle?: string
    /** 桌面最大宽度，如 max-w-2xl */
    maxWidth?: string
    closeOnBackdrop?: boolean
  }>(),
  {
    subtitle: '',
    maxWidth: 'max-w-2xl',
    closeOnBackdrop: true
  }
)

const emit = defineEmits<{ (event: 'close'): void }>()

function close(): void {
  emit('close')
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') close()
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      document.addEventListener('keydown', onKeydown)
      document.body.style.overflow = 'hidden'
    } else {
      document.removeEventListener('keydown', onKeydown)
      document.body.style.overflow = ''
    }
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})
</script>

<template>
  <Teleport to="body">
    <transition name="modal">
      <div
        v-if="open"
        class="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-0 backdrop-blur-sm sm:items-center sm:p-4"
        @click.self="closeOnBackdrop ? close() : undefined"
      >
        <div
          class="flex max-h-[92vh] w-full flex-col overflow-hidden rounded-t-2xl border border-gold-400/25 bg-felt-900 shadow-table sm:rounded-2xl"
          :class="maxWidth"
          role="dialog"
          aria-modal="true"
          :aria-label="title"
        >
          <header
            class="flex items-start gap-3 border-b border-gold-400/15 px-4 py-3 sm:px-5 sm:py-4"
          >
            <div class="min-w-0 flex-1">
              <h2 class="truncate text-base font-semibold text-cream-100 sm:text-lg">{{ title }}</h2>
              <p v-if="subtitle" class="mt-0.5 text-[11px] leading-snug text-ink-300/70">
                {{ subtitle }}
              </p>
            </div>
            <button
              type="button"
              class="rounded-lg p-1.5 text-ink-300/70 transition hover:bg-cream-100/5 hover:text-cream-100"
              aria-label="关闭"
              @click="close"
            >
              <X class="h-4 w-4" />
            </button>
          </header>

          <div class="min-h-0 flex-1 overflow-y-auto px-4 py-4 sm:px-5">
            <slot />
          </div>

          <footer
            v-if="$slots.footer"
            class="action-bar border-t border-gold-400/15 bg-felt-950/60 px-4 pt-3 sm:px-5"
          >
            <slot name="footer" />
          </footer>
        </div>
      </div>
    </transition>
  </Teleport>
</template>

<style scoped>
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.18s ease;
}
.modal-enter-active > div,
.modal-leave-active > div {
  transition: transform 0.2s ease;
}
.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}
.modal-enter-from > div,
.modal-leave-to > div {
  transform: translateY(16px);
}
@media (prefers-reduced-motion: reduce) {
  .modal-enter-active,
  .modal-leave-active,
  .modal-enter-active > div,
  .modal-leave-active > div {
    transition: none;
  }
}
</style>
