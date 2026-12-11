import { nextTick, onBeforeUnmount, watch, type Ref } from 'vue'

const FOCUSABLE_SELECTOR = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])',
].join(',')

export function useOverlayFocus(
  open: Ref<boolean>,
  panel: Ref<HTMLElement | null>,
  options: { initialFocusSelector?: () => string | undefined; onEscape: () => void },
) {
  let returnFocus: HTMLElement | null = null

  function focusableElements() {
    if (!panel.value) return []
    return Array.from(panel.value.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR))
      .filter(element => !element.hasAttribute('hidden') && element.getAttribute('aria-hidden') !== 'true')
  }

  async function focusPanel() {
    returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
    await nextTick()
    const selector = options.initialFocusSelector?.()
    const requested = selector ? panel.value?.querySelector<HTMLElement>(selector) : null
    const target = requested ?? focusableElements()[0] ?? panel.value
    target?.focus({ preventScroll: true })
  }

  function restoreFocus() {
    if (returnFocus?.isConnected) returnFocus.focus({ preventScroll: true })
    returnFocus = null
  }

  function handleKeydown(event: KeyboardEvent) {
    if (!open.value || !panel.value) return
    if (event.key === 'Escape') {
      event.preventDefault()
      options.onEscape()
      return
    }
    if (event.key !== 'Tab') return
    const elements = focusableElements()
    if (elements.length === 0) {
      event.preventDefault()
      panel.value.focus({ preventScroll: true })
      return
    }
    const first = elements[0]
    const last = elements[elements.length - 1]
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first.focus()
    }
  }

  watch(open, (isOpen, wasOpen) => {
    if (isOpen) void focusPanel()
    else if (wasOpen) restoreFocus()
  }, { immediate: true })

  onBeforeUnmount(restoreFocus)

  return { handleKeydown }
}
