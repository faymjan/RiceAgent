<template>
  <aside class="app-sidecar-shell" aria-label="上下文面板"><slot /></aside>
</template>

<style scoped>
.app-sidecar-shell { background: var(--v2-color-navigation-surface); border-left: 1px solid var(--v2-color-border-strong); box-shadow: -1px 0 0 color-mix(in srgb, var(--v2-color-border-subtle) 54%, transparent); min-width: var(--v2-context-panel-min); width: var(--v2-context-panel-default); }
</style>
