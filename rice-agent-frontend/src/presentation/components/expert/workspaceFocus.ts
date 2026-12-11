/** Keep focused controls clear of mobile navigation and the software keyboard. */
export function revealWorkspaceControl(event: FocusEvent) {
  const control = event.target
  if (!(control instanceof HTMLElement) || !control.matches('input, select, textarea') || !window.matchMedia('(max-width: 767px)').matches) return
  requestAnimationFrame(() => control.scrollIntoView({ block: 'center', behavior: 'instant' }))
}
