<template>
  <div class="app-tabs" role="tablist" :aria-label="label">
    <button
      v-for="(item, index) in items"
      :id="tabId(item.id)"
      :key="item.id"
      :ref="element => setTabRef(element, index)"
      class="app-tabs__tab"
      :class="{ 'app-tabs__tab--selected': item.id === modelValue }"
      type="button"
      role="tab"
      :aria-selected="item.id === modelValue"
      :aria-controls="item.panelId || panelId(item.id)"
      :tabindex="item.id === modelValue ? 0 : -1"
      :disabled="item.disabled"
      @click="select(item.id)"
      @keydown="handleKeydown($event, index)"
    >
      <span>{{ item.label }}</span>
      <span v-if="item.count !== undefined" class="app-tabs__count">{{ item.count }}</span>
    </button>
  </div>
</template>

<script setup lang="ts">
import type { ComponentPublicInstance } from 'vue'

interface TabItem {
  id: string
  label: string
  panelId?: string
  count?: number
  disabled?: boolean
}

const props = withDefaults(defineProps<{
  modelValue: string
  items: TabItem[]
  label?: string
  idPrefix?: string
}>(), { label: '页面分区', idPrefix: 'app-tabs' })

const emit = defineEmits<{ (event: 'update:modelValue', value: string): void }>()
const tabRefs: Array<HTMLButtonElement | null> = []

function setTabRef(element: Element | ComponentPublicInstance | null, index: number) {
  tabRefs[index] = element instanceof HTMLButtonElement ? element : null
}
function tabId(id: string) { return `${props.idPrefix}-tab-${id}` }
function panelId(id: string) { return `${props.idPrefix}-panel-${id}` }
function select(id: string) { emit('update:modelValue', id) }

function handleKeydown(event: KeyboardEvent, index: number) {
  const enabled = props.items.map((item, itemIndex) => ({ item, itemIndex })).filter(({ item }) => !item.disabled)
  const current = enabled.findIndex(entry => entry.itemIndex === index)
  let target = current
  if (event.key === 'ArrowRight') target = (current + 1) % enabled.length
  else if (event.key === 'ArrowLeft') target = (current - 1 + enabled.length) % enabled.length
  else if (event.key === 'Home') target = 0
  else if (event.key === 'End') target = enabled.length - 1
  else return
  event.preventDefault()
  const next = enabled[target]
  if (!next) return
  select(next.item.id)
  tabRefs[next.itemIndex]?.focus()
}
</script>

<style scoped>
.app-tabs { align-items: center; background: var(--v2-color-navigation-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); box-shadow: inset 0 -1px 0 var(--v2-color-border-strong); display: flex; font-family: var(--app-font-family); gap: var(--app-space-1); overflow-x: auto; padding: var(--v2-space-1); }
.app-tabs__tab { align-items: center; background: transparent; border: 0; border-bottom: 3px solid transparent; color: var(--app-color-text-secondary); display: inline-flex; flex: 0 0 auto; font-size: var(--app-type-label-size); font-weight: var(--app-type-label-weight); gap: var(--app-space-2); min-height: 40px; padding: 0 var(--app-space-3); }
.app-tabs__tab:hover:not(:disabled) { background: var(--app-color-surface-muted); color: var(--app-color-text-primary); }
.app-tabs__tab--selected { background: var(--v2-color-interactive-surface); border-bottom-color: var(--app-color-primary); color: var(--v2-color-brand-active); font-weight: 600; }
.app-tabs__tab:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.app-tabs__tab:disabled { cursor: not-allowed; opacity: .5; }
.app-tabs__count { background: var(--app-color-surface-muted); border-radius: var(--app-radius-pill); font-size: var(--app-type-caption-size); min-width: 20px; padding-inline: var(--app-space-1); text-align: center; }
</style>
