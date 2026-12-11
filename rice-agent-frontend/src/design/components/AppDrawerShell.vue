<template>
  <aside class="app-drawer-shell" aria-label="详情面板"><slot /></aside>
</template>

<style scoped>
.app-drawer-shell { background: var(--v2-color-object-surface); border-left: var(--v2-divider); box-shadow: var(--v2-shadow-overlay); min-width: min(100%, var(--v2-context-panel-default)); }
</style>
