<template>
  <Teleport to="body">
    <Transition name="app-modal">
      <div v-if="open" class="app-modal" @mousedown.self="handleBackdrop">
        <section
          ref="panel"
          class="app-modal__panel"
          role="dialog"
          aria-modal="true"
          :aria-labelledby="titleId"
          :aria-describedby="description ? descriptionId : undefined"
          tabindex="-1"
          @keydown="handleKeydown"
        >
          <header class="app-modal__header">
            <div>
              <h2 :id="titleId">{{ title }}</h2>
              <p v-if="description" :id="descriptionId">{{ description }}</p>
            </div>
            <button class="app-modal__close" type="button" :aria-label="closeLabel" @click="$emit('close')"><X :size="19" aria-hidden="true" /></button>
          </header>
          <div class="app-modal__body"><slot /></div>
          <footer v-if="$slots.footer" class="app-modal__footer"><slot name="footer" /></footer>
        </section>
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
  description?: string
  closeLabel?: string
  closeOnBackdrop?: boolean
  closeOnEscape?: boolean
  initialFocusSelector?: string
}>(), {
  description: '',
  closeLabel: '关闭对话框',
  closeOnBackdrop: true,
  closeOnEscape: true,
  initialFocusSelector: undefined,
})

const emit = defineEmits<{ (event: 'close'): void }>()
const panel = ref<HTMLElement | null>(null)
const uid = getCurrentInstance()?.uid ?? 0
const titleId = computed(() => `app-modal-title-${uid}`)
const descriptionId = computed(() => `app-modal-description-${uid}`)
const { handleKeydown } = useOverlayFocus(toRef(props, 'open'), panel, {
  initialFocusSelector: () => props.initialFocusSelector,
  onEscape: () => { if (props.closeOnEscape) emit('close') },
})

function handleBackdrop() {
  if (props.closeOnBackdrop) emit('close')
}
</script>

<style scoped>
.app-modal { align-items: center; background: var(--app-color-overlay); display: flex; inset: 0; justify-content: center; padding: var(--app-space-6); position: fixed; z-index: var(--v2-z-modal); }
.app-modal__panel { background: var(--app-color-surface); border: 1px solid var(--app-color-border); border-radius: var(--app-radius-4); box-shadow: var(--app-shadow-2); color: var(--app-color-text-primary); display: flex; flex-direction: column; font-family: var(--app-font-family); max-height: calc(100vh - var(--app-space-12)); max-width: 100%; outline: 0; width: min(560px, 100%); }
.app-modal__panel:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.app-modal__header, .app-modal__footer { align-items: flex-start; border-bottom: 1px solid var(--app-color-border); display: flex; gap: var(--app-space-3); justify-content: space-between; padding: var(--app-space-4) var(--app-space-6); }
.app-modal__footer { align-items: center; border-bottom: 0; border-top: 1px solid var(--app-color-border); justify-content: flex-end; }
.app-modal__header h2 { font-size: var(--app-type-h2-size); font-weight: var(--app-type-h2-weight); line-height: var(--app-type-h2-line-height); margin: 0; }
.app-modal__header p { color: var(--app-color-text-secondary); font-size: var(--app-type-body-size); line-height: var(--app-type-body-line-height); margin: var(--app-space-1) 0 0; }
.app-modal__close { align-items: center; background: transparent; border: 0; border-radius: var(--app-radius-2); color: var(--app-color-text-secondary); display: inline-flex; flex: 0 0 auto; font-size: var(--app-type-h2-size); height: var(--v2-control-md); justify-content: center; width: var(--v2-control-md); }
.app-modal__close:hover { background: var(--app-color-surface-muted); }
.app-modal__close:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.app-modal__body { overflow: auto; padding: var(--app-space-6); }
.app-modal-enter-active, .app-modal-leave-active { transition: opacity var(--app-motion-normal); }
.app-modal-enter-active .app-modal__panel, .app-modal-leave-active .app-modal__panel { transition: opacity var(--app-motion-normal), transform var(--app-motion-normal); }
.app-modal-enter-from, .app-modal-leave-to, .app-modal-enter-from .app-modal__panel, .app-modal-leave-to .app-modal__panel { opacity: 0; }
.app-modal-enter-from .app-modal__panel, .app-modal-leave-to .app-modal__panel { transform: translateY(var(--app-space-2)); }
</style>
