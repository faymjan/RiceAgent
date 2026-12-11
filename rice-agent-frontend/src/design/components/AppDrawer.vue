<template>
  <Teleport to="body">
    <Transition name="app-drawer">
      <div v-if="open" class="app-drawer" @mousedown.self="handleBackdrop">
        <aside
          ref="panel"
          class="app-drawer__panel"
          :class="`app-drawer__panel--${side}`"
          role="dialog"
          aria-modal="true"
          :aria-labelledby="titleId"
          tabindex="-1"
          @keydown="handleKeydown"
        >
          <header class="app-drawer__header">
            <h2 :id="titleId">{{ title }}</h2>
            <button class="app-drawer__close" type="button" :aria-label="closeLabel" @click="$emit('close')"><X :size="19" aria-hidden="true" /></button>
          </header>
          <div class="app-drawer__body"><slot /></div>
          <footer v-if="$slots.footer" class="app-drawer__footer"><slot name="footer" /></footer>
        </aside>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, getCurrentInstance, ref, toRef } from 'vue'
import { X } from '@lucide/vue'
import { useOverlayFocus } from '../useOverlayFocus'

const props = withDefaults(defineProps<{
  open: boolean
  title: string
  side?: 'left' | 'right'
  closeLabel?: string
  closeOnBackdrop?: boolean
  closeOnEscape?: boolean
  initialFocusSelector?: string
}>(), {
  side: 'right',
  closeLabel: '关闭抽屉',
  closeOnBackdrop: true,
  closeOnEscape: true,
  initialFocusSelector: undefined,
})

const emit = defineEmits<{ (event: 'close'): void }>()
const panel = ref<HTMLElement | null>(null)
const uid = getCurrentInstance()?.uid ?? 0
const titleId = computed(() => `app-drawer-title-${uid}`)
const { handleKeydown } = useOverlayFocus(toRef(props, 'open'), panel, {
  initialFocusSelector: () => props.initialFocusSelector,
  onEscape: () => { if (props.closeOnEscape) emit('close') },
})

function handleBackdrop() {
  if (props.closeOnBackdrop) emit('close')
}
</script>

<style scoped>
.app-drawer { background: var(--app-color-overlay); display: flex; inset: 0; position: fixed; z-index: var(--v2-z-overlay); }
.app-drawer__panel { background: var(--app-color-surface); box-shadow: var(--app-shadow-2); color: var(--app-color-text-primary); display: flex; flex-direction: column; font-family: var(--app-font-family); height: 100%; max-width: 100%; outline: 0; width: min(440px, 100%); }
.app-drawer__panel--right { margin-left: auto; }
.app-drawer__panel--left { margin-right: auto; }
.app-drawer__panel:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.app-drawer__header, .app-drawer__footer { align-items: center; border-bottom: 1px solid var(--app-color-border); display: flex; gap: var(--app-space-3); justify-content: space-between; padding: var(--app-space-4) var(--app-space-6); }
.app-drawer__footer { border-bottom: 0; border-top: 1px solid var(--app-color-border); justify-content: flex-end; }
.app-drawer__header h2 { font-size: var(--app-type-h2-size); font-weight: var(--app-type-h2-weight); line-height: var(--app-type-h2-line-height); margin: 0; }
.app-drawer__close { align-items: center; background: transparent; border: 0; border-radius: var(--app-radius-2); color: var(--app-color-text-secondary); display: inline-flex; font-size: var(--app-type-h2-size); height: var(--v2-control-md); justify-content: center; width: var(--v2-control-md); }
.app-drawer__close:hover { background: var(--app-color-surface-muted); }
.app-drawer__close:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.app-drawer__body { flex: 1; overflow: auto; padding: var(--app-space-6); }
.app-drawer-enter-active, .app-drawer-leave-active { transition: opacity var(--app-motion-normal); }
.app-drawer-enter-active .app-drawer__panel, .app-drawer-leave-active .app-drawer__panel { transition: transform var(--app-motion-normal); }
.app-drawer-enter-from, .app-drawer-leave-to { opacity: 0; }
.app-drawer-enter-from .app-drawer__panel--right, .app-drawer-leave-to .app-drawer__panel--right { transform: translateX(100%); }
.app-drawer-enter-from .app-drawer__panel--left, .app-drawer-leave-to .app-drawer__panel--left { transform: translateX(-100%); }
</style>
