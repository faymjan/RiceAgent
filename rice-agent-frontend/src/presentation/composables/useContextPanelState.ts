import { ref } from 'vue'

const desktopExpanded = ref(true)
const compactOpen = ref(false)

export function useContextPanelState() {
  function openForViewport() {
    if (typeof window !== 'undefined' && window.matchMedia('(max-width: 1599px)').matches) compactOpen.value = true
    else desktopExpanded.value = true
  }

  function closeForViewport() {
    if (typeof window !== 'undefined' && window.matchMedia('(max-width: 1599px)').matches) compactOpen.value = false
    else desktopExpanded.value = false
  }

  return { desktopExpanded, compactOpen, openForViewport, closeForViewport }
}
